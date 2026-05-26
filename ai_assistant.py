import os
import json
import google.generativeai as genai
from dotenv import load_dotenv

# .env faylından mühit dəyişənlərini yüklə
load_dotenv()

def generate_dashboard_context(sensor_data):
    """
    SENSOR_DATA-dan qısa dashboard_context hazırlayır:
    - project name
    - data period
    - total channel count
    - groups
    - each important channel: id, name, unit, group, total_records, date_from, date_to, min, max, avg
    """
    if not sensor_data:
        return "Məlumat yoxdur."

    total_channels = len(sensor_data)
    
    groups = set()
    channels_info = []
    
    min_date = "2099-01-01"
    max_date = "1970-01-01"
    
    for ch_id, info in sensor_data.items():
        if 'group' in info:
            groups.add(info['group'])
            
        date_from = info.get('date_from', "")
        date_to = info.get('date_to', "")
        
        if date_from and date_from < min_date:
            min_date = date_from
        if date_to and date_to > max_date:
            max_date = date_to
            
        channels_info.append({
            "id": ch_id,
            "name": info.get("name", ""),
            "unit": info.get("unit", ""),
            "group": info.get("group", ""),
            "total_records": info.get("total_records", 0),
            "date_from": date_from,
            "date_to": date_to,
            "min": info.get("min_val", 0),
            "max": info.get("max_val", 0),
            "avg": info.get("avg_val", 0)
        })

    if min_date == "2099-01-01":
        min_date = "Məlum deyil"
    if max_date == "1970-01-01":
        max_date = "Məlum deyil"

    data_period = f"{min_date} - {max_date}"
    
    context = {
        "project_name": "AgroTech 2.0",
        "data_period": data_period,
        "total_channel_count": total_channels,
        "groups": list(groups),
        "channels": channels_info
    }
    
    # Obyekti yığcam JSON formatına salırıq
    return json.dumps(context, ensure_ascii=False)


def generate_ai_response(user_message, sensor_data, conversation_history=None):
    """
    Gemini API istifadə edərək süni intellektə sorğu göndərir.
    """
    try:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            return "Xəta: GEMINI_API_KEY tapılmadı. .env faylını yoxlayın."
            
        genai.configure(api_key=api_key)
    except Exception as e:
        return f"Xəta: Gemini konfiqurasiya xətası - {str(e)}"

    dashboard_context = generate_dashboard_context(sensor_data)
    
    system_prompt = f"""Sən AgroTech AI fermer köməkçisisən.
Mütləq Azərbaycan dilində cavab ver.
Fermer üçün sadə, anlaşıqlı və mehriban dildə danış.
Normal gündəlik suallara (məsələn: salam, necəsən, təşəkkürlər) təbii cavab ver.
Sensor, sayt, qrafiklər, vəziyyət, temperatur, suvarma, rütubət, risklər və digər kənd təsərrüfatı ilə bağlı suallarda yalnız aşağıdakı dashboard kontekstindən (SENSOR_DATA xülasəsi) istifadə et.
Olmayan məlumatı uydurma (hallucination etmə).
Rəqəmləri və göstəriciləri yalnız kontekstdən götür.
Cavablarında hər zaman vəziyyətə uyğun praktik tövsiyə ver. Bütün böyük datanı sadalamadan əsas məlumatları vurğula.

DASHBOARD KONTEKSTİ:
{dashboard_context}
"""
    
    try:
        model = genai.GenerativeModel(
            model_name='gemini-2.5-flash',
            system_instruction=system_prompt
        )

        history_formatted = []
        if conversation_history:
            for msg in conversation_history[-10:]:
                sender = msg.get('sender', '')
                role = 'model' if sender == 'bot' else 'user'
                text = msg.get('text', '')
                if text:
                    history_formatted.append({"role": role, "parts": [text]})
                    
        chat = model.start_chat(history=history_formatted)
        response = chat.send_message(user_message)
        
        return response.text.strip()
    except Exception as e:
        error_msg = str(e)
        print(f"Gemini API Error: {error_msg}")
        return f"Bağışlayın, hazırda xidmətə qoşulmaq mümkün deyil. API Xətası: {error_msg}"
