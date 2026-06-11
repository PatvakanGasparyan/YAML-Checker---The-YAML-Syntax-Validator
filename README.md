# YAML Validator

Онлайн-инструмент для проверки синтаксиса YAML и автоматического исправления ошибок с помощью ИИ.

## Что он умеет:
* **Проверка:** Вставь свой YAML, нажми кнопку, и сервис покажет, где ошибка (номер строки и описание).
* **Исправление:** Кнопка «Fix with AI» сама исправит ошибки с помощью GPT-4o-mini.
* **Детали:** Показывает разницу (diff) — что именно изменилось после исправления.

---

## Как запустить проект локально

**Вам понадобятся:**
1. Установленный **Docker Desktop**.
2. **OpenAI API Key** (можно получить здесь: [platform.openai.com](https://platform.openai.com/api-keys)).

**Шаги:**

1. **Скачайте проект:**
   ```bash
   git clone [https://github.com/PatvakanGasparyan/YAML-Checker---The-YAML-Syntax-Validator.git](https://github.com/PatvakanGasparyan/YAML-Checker---The-YAML-Syntax-Validator.git)
   cd YAML-Checker---The-YAML-Syntax-Validator
