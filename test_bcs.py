import requests

# ВСТАВЬТЕ ВАШ ТОКЕН ТУТ
REFRESH_TOKEN = "eyJhbGciOiJIUzUxMiIsInR5cCIgOiAiSldUIiwia2lkIiA6ICJhYTk0ZWExNC1jNDdlLTRhNmQtYjZlYy1hMjQ3NmVjNTYwMTMifQ.eyJleHAiOjE3NzM5MjM0NTgsImlhdCI6MTc2NjE0NzQ1OCwianRpIjoiYzIxMDRlNDgtZTNhNi00MGJiLTgzNzctMjg2OGVhYzBjMTkwIiwiaXNzIjoiaHR0cHM6Ly9pbnQubXlicm9rZXIuZ2xvYmFsLmJjcy90cmFkZS1hcGkta2V5Y2xvYWsvcmVhbG1zL3RyYWRlYXBpIiwiYXVkIjoiaHR0cHM6Ly9pbnQubXlicm9rZXIuZ2xvYmFsLmJjcy90cmFkZS1hcGkta2V5Y2xvYWsvcmVhbG1zL3RyYWRlYXBpIiwic3ViIjoiZjo4YjcyMzhhNy1kMzc5LTQzZTItYTZkMS0yOTkzM2U3YmMzMjU6Njg0ZGQ1NjAtYmFmNC00NTRhLWE5ODMtYzRmZDA1Zjg1ZWE5IiwidHlwIjoiUmVmcmVzaCIsImF6cCI6InRyYWRlLWFwaS13cml0ZSIsInNpZCI6ImRkZDliZDFhLWNhNDYtNDFiMC1hYjc3LTUzZTMxYWQ4MmVlYyIsInNjb3BlIjoib3BlbmlkIHJvbGVzIGFjciB3ZWItb3JpZ2lucyBiYXNpYyJ9.UMuAiPMys-g5hrfwb0P4SJ3p2Mg_WiGtHYfFJj04eQH6FcsEylT3I-bngwyvcycoSEhVWyP93PM5n5YdHkmXJQ "

url = "https://trade-api.bcs.ru/http/authorization"
headers = {
    "X-Refresh-Token": REFRESH_TOKEN,
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

print("Отправка запроса в БКС...")
try:
    response = requests.post(url, headers=headers, timeout=15)
    print(f"Статус ответа: {response.status_code}")
    print("--- НАЧАЛО ОТВЕТА ---")
    print(response.text)
    print("--- КОНЕЦ ОТВЕТА ---")
    
    if response.status_code == 200:
        print("\nПопытка прочитать как JSON...")
        print(response.json())
except Exception as e:
    print(f"Произошла ошибка: {e}")
