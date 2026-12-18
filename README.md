# Shop Lab

Навчальний вебзастосунок для роботи з БД `Shop_Lab1_11`: таблиці, процедура, функції та обробка помилки SQL Server.

**Стек:** Python, Flask, pyodbc, Microsoft SQL Server.

## Запуск (Windows)

1. Запустіть SQL Server. Виконайте скрипти:

   ```powershell
   sqlcmd -S ".\SQLEXPRESS" -E -f 65001 -i ".\sql\01_schema_and_data.sql"
   sqlcmd -S ".\SQLEXPRESS" -E -f 65001 -i ".\sql\02_demo_exception.sql"
   ```

2. Створіть `config.ini` з шаблону та налаштуйте підключення:

   ```powershell
   Copy-Item config.example.ini config.ini
   ```

3. Встановіть залежності й запустіть застосунок:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python app.py
   ```

Відкрийте <http://127.0.0.1:5000>.

## Можливості

- Перегляд відділів, працівників, товарів і продажів.
- Реєстрація продажу через `dbo.usr_ins_sale`.
- Виклик `dbo.count_goods` і `dbo.BestSellingGoods`.
- Демонстрація серверного виключення через `dbo.usp_demo_user_exception`.
