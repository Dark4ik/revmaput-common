# Схема базы данных (Спринт 1)

В данном разделе представлена ER-диаграмма базы данных, реализованной с помощью миграций Alembic. 

Схема полностью соответствует Дополнению №1 (раздел 2) и включает следующие таблицы:
- Пользователи и профили (`users`, `patient_profiles`)
- Скрининг (`screening_sessions`, `screening_answers`, `screening_results`)
- Дневник и кабинет (`symptom_entries`, `medications`, `medication_intake_log`, `lab_results`, `visits`, `reminders`, `report_exports`)
- Контент и аудит (`knowledge_articles`, `access_audit`)

## ER-диаграмма

<img width="1071" height="864" alt="darabase_schema" src="https://github.com/user-attachments/assets/ba9b16d2-6b4c-45c5-a8f1-8f270c4282ad" />
