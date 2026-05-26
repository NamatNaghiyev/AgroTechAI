"""
AgroTech AI - Gemini Xidməti
Gemini API ilə istixana sensor datası əsasında cavab hazırlayır.
API key yalnız bu backend faylından istifadə olunur, frontend-ə çıxmır.
"""

import os
import json
from pathlib import Path
from dotenv import load_dotenv

# .env faylını yüklə
load_dotenv()

# google-genai yeni SDK-nı import et
try:
    from google import genai
    from google.genai import types
    _SDK_AVAILABLE = True
except ImportError:
    _SDK_AVAILABLE = False

# Sabitlər
MAX_MESSAGE_LENGTH = 1000  # İstifadəçi mesajı üçün maksimum simvol
MAX_HISTORY_TURNS = 10     # Saxlanılan söhbət tarixi


def _get_client():
    """
    Gemini API clientini yaradır.
    API key mütləq .env faylında olmalıdır.
    """
    if not _SDK_AVAILABLE:
        raise RuntimeError(
            "google-genai paketi qurulmayıb. "
            "Terminal-da bu komutu işlədin: pip install google-genai python-dotenv"
        )

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY tapılmadı. "
            ".env faylında GEMINI_API_KEY=... əlavə edin."
        )

    return genai.Client(api_key=api_key)


def _get_model_name() -> str:
    """
    Model adını env dəyişənindən götürür.
    Varsayılan olaraq gemini-2.5-flash istifadə olunur.
    """
    return os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()


def build_system_prompt(dashboard_context: str) -> str:
    """
    Chatbot üçün sistem promptunu hazırlayır.
    Yalnız kənd təsərrüfatı mövzularında cavab verir.
    """
    return f"""Sən AgroTech AI Köməkçisisən — istixana iqlim nəzarəti sistemi üçün hazırlanmış aqrar süni intellektsən.

ƏSAS QAYDALAR:
1. Mütləq Azərbaycan dilində cavab ver.
2. Fermerə sadə, aydın və mehriban dildə danış.
3. Tibbi, hüquqi, maliyyə və layihəyə aid olmayan mövzularda özünü ekspert kimi göstərmə.
4. Sensor datası yoxdursa və ya yetərsizdirsə, bunu açıq de — uydurma cavab vermə.
5. Rəqəmləri yalnız aşağıda verilən dashboard kontekstindən götür.
6. Gündəlik salamlaşma və sadə suallara (salam, necəsən, təşəkkürlər) mehribanlıqla cavab ver.

CAVAB FORMATI (sensor sualları üçün):
• Əvvəl vəziyyəti qısa izah et
• Sonra səbəbini de
• Sonra praktik tövsiyə ver
• Risk varsa xəbərdarlıq et (⚠️ işarəsi ilə)
• Data yetərsizdirsə açıq bildir

İSTİXANA SENSORSİSTEMİ:
- Temperatura (°C): İstixana daxili və xarici temperaturları
- Rütubət (%): Nisbi rütubət
- CO₂ (ppm): Karbon dioksid konsentrasiyası
- Su temperaturu, EC, pH
- Isıtma, ventilyasiya, pərdə sistemləri
- Enerji istifadəsi

RİSK NORMALARI (istixana üçün):
• Temperatur: 15-30°C (bitkilər üçün ideal), >35°C xəbərdarlıq, >40°C kritik
• Rütubət: 60-80% (ideal), >85% göbələk/xəstəlik riski, <40% quruluq riski
• CO₂: 400-1200 ppm (normal), >1500 ppm yüksək
• Su pH: 5.5-6.5 (hidroponika üçün ideal)

MƏHSUL TÖVSIYƏLƏRI:
• Pomidor: 18-25°C, rütubət 65-75%
• Xiyar: 20-28°C, rütubət 70-80%
• Bibər: 18-26°C, rütubət 60-70%
• Salat: 15-20°C, rütubət 60-70%
• Nar, alma, heyva: 15-28°C, rütubət 50-65%

DASHBOARD KONTEKSTİ (sensor statistikaları):
{dashboard_context}
"""


def generate_dashboard_context(sensor_data: dict) -> str:
    """
    SENSOR_DATA-dan qısa dashboard konteksti hazırlayır.
    Yalnız əsas statistika məlumatlarını (min, max, avg) göndərir.
    """
    if not sensor_data:
        return "Sensor datası tapılmadı."

    total_channels = len(sensor_data)
    groups = set()
    channels_info = []
    min_date = "2099-01-01"
    max_date = "1970-01-01"

    for ch_id, info in sensor_data.items():
        if "group" in info:
            groups.add(info["group"])

        date_from = info.get("date_from", "")
        date_to = info.get("date_to", "")

        if date_from and date_from < min_date:
            min_date = date_from
        if date_to and date_to > max_date:
            max_date = date_to

        channels_info.append({
            "id": ch_id,
            "ad": info.get("name", ""),
            "vahid": info.get("unit", ""),
            "qrup": info.get("group", ""),
            "olcum_sayi": info.get("total_records", 0),
            "tarixden": date_from,
            "tarixe": date_to,
            "min": round(info.get("min_val", 0), 2),
            "max": round(info.get("max_val", 0), 2),
            "ort": round(info.get("avg_val", 0), 2),
        })

    if min_date == "2099-01-01":
        min_date = "Məlum deyil"
    if max_date == "1970-01-01":
        max_date = "Məlum deyil"

    context = {
        "sistem": "AgroTech İstixana İqlim Nəzarəti (Priva VP9508)",
        "data_dovru": f"{min_date} → {max_date}",
        "cem_kanal_sayi": total_channels,
        "qruplar": sorted(list(groups)),
        "kanallar": channels_info[:50],  # Prompt həcmini azaltmaq üçün max 50 kanal
    }

    return json.dumps(context, ensure_ascii=False, indent=2)


def generate_ai_response(
    user_message: str,
    sensor_data: dict,
    conversation_history: list | None = None,
) -> dict:
    """
    Gemini API-yə sorğu göndərir və cavab qaytarır.

    Args:
        user_message: İstifadəçinin sualı (max 1000 simvol)
        sensor_data: Dashboard sensor məlumatları
        conversation_history: Əvvəlki söhbət tarixi [{sender, text}]

    Returns:
        {
            "answer": "AI cavabı",
            "used_sensor_data": True/False,
            "error": None veya xəta mesajı
        }
    """
    # Mesaj uzunluğunu yoxla
    user_message = user_message.strip()
    if not user_message:
        return {
            "answer": "Zəhmət olmasa sual yazın.",
            "used_sensor_data": False,
            "error": None,
        }

    if len(user_message) > MAX_MESSAGE_LENGTH:
        return {
            "answer": f"Mesaj çox uzundur (max {MAX_MESSAGE_LENGTH} simvol). Qısaldın.",
            "used_sensor_data": False,
            "error": "message_too_long",
        }

    # Sensor datası varmı?
    has_sensor_data = bool(sensor_data)

    try:
        # Gemini clientini yarat
        client = _get_client()
        model_name = _get_model_name()

        # Dashboard kontekstini hazırla
        dashboard_context = generate_dashboard_context(sensor_data) if has_sensor_data else "Hazırda sensor datası tapılmadı."

        # Sistem promptu
        system_prompt = build_system_prompt(dashboard_context)

        # Söhbət tarixini hazırla (yeni SDK formatı)
        history_contents = []
        if conversation_history:
            for msg in conversation_history[-MAX_HISTORY_TURNS:]:
                sender = msg.get("sender", "")
                text = msg.get("text", "").strip()
                if not text:
                    continue
                role = "model" if sender == "bot" else "user"
                history_contents.append(
                    types.Content(
                        role=role,
                        parts=[types.Part(text=text)],
                    )
                )

        # İstifadəçi mesajını əlavə et
        history_contents.append(
            types.Content(
                role="user",
                parts=[types.Part(text=user_message)],
            )
        )

        # Gemini API-yə sorğu göndər (yeni SDK)
        response = client.models.generate_content(
            model=model_name,
            contents=history_contents,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                max_output_tokens=1500,
                temperature=0.7,
            ),
        )

        answer = response.text.strip() if response.text else "Cavab alınmadı."

        return {
            "answer": answer,
            "used_sensor_data": has_sensor_data,
            "error": None,
        }

    except RuntimeError as exc:
        # Konfiqurasiya xetalari (API key yoxdur, paket qurulmayib)
        error_msg = str(exc)
        print(f"[AgroTech AI] Konfiqurasiya xetasi: {error_msg}")
        return {
            "answer": f"⚠️ Sistem xətası: {error_msg}",
            "used_sensor_data": False,
            "error": "config_error",
        }

    except Exception as exc:
        # Gemini API xetalari
        error_msg = str(exc)
        print(f"[AgroTech AI] Gemini API xetasi: {error_msg}")

        # Istifadeciye texniki olmayan xeta mesaji goster
        user_friendly = (
            "Bağışlayın, hazırda AI xidməti müvəqqəti əlçatmazdır. "
            "Bir az sonra yenidən cəhd edin."
        )
        return {
            "answer": user_friendly,
            "used_sensor_data": False,
            "error": "api_error",
        }
