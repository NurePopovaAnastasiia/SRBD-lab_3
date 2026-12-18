import configparser
import os
import re
from pathlib import Path

import pyodbc
from flask import Flask, flash, redirect, render_template, request, url_for


ROOT = Path(__file__).resolve().parent
CONFIG_PATH = Path(os.environ.get("DB_CONFIG_FILE", ROOT / "config.ini"))
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or os.urandom(32)


def get_connection():
    config = configparser.ConfigParser()
    if not CONFIG_PATH.is_file():
        raise FileNotFoundError(
            f"Файл налаштувань не знайдено: {CONFIG_PATH}. "
            "Скопіюйте config.example.ini до config.ini та налаштуйте підключення."
        )
    config.read(CONFIG_PATH, encoding="utf-8")
    settings = config["database"]
    parts = [
        f"DRIVER={{{settings.get('driver', 'ODBC Driver 18 for SQL Server')}}}",
        f"SERVER={settings['server']}",
        f"DATABASE={settings.get('database', 'Shop_Lab1_11')}",
        f"Encrypt={settings.get('encrypt', 'yes')}",
        f"TrustServerCertificate={settings.get('trust_server_certificate', 'yes')}",
    ]
    if settings.getboolean("trusted_connection", fallback=True):
        parts.append("Trusted_Connection=yes")
    else:
        parts.extend(
            [
                f"UID={settings['username']}",
                f"PWD={settings['password']}",
            ]
        )
    return pyodbc.connect(";".join(parts), timeout=5)


def fetch_rows(cursor, statement, params=()):
    cursor.execute(statement, *params)
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def database_error_message(error):
    if isinstance(error, FileNotFoundError):
        return str(error)
    if isinstance(error, KeyError):
        return f"Перевірте параметр {error.args[0]!r} у файлі config.ini."
    if isinstance(error, pyodbc.Error):
        for detail in reversed(error.args):
            if isinstance(detail, str) and "[SQL Server]" in detail:
                if "51001" in detail:
                    return "Демонстраційне виключення SQL Server (код 51001)."
                message = detail.split("[SQL Server]", 1)[1].strip()
                message = re.sub(
                    r"\s+\(\d+\)(?:\s+\(SQLExecDirectW\))?\s*$", "", message
                )
                return f"SQL Server: {message}"
        state = error.args[0] if error.args else "невідомий стан"
        if str(state).startswith("08"):
            return (
                "Не вдалося підключитися до SQL Server. Перевірте, що служба "
                "працює, а сервер і база даних правильно вказані в config.ini."
            )
        return f"Помилка SQL Server (код стану {state})."
    return str(error)


def load_page_data(price_limit, worker_name):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        departments = fetch_rows(
            cursor,
            """
            SELECT d.DEPT_ID, d.NAME, d.INFO,
                   COALESCE(w.WorkerCount, 0) AS WorkerCount,
                   COALESCE(g.GoodsCount, 0) AS GoodsCount
            FROM dbo.Departments d
            LEFT JOIN (
                SELECT DEPT_ID, COUNT(*) AS WorkerCount
                FROM dbo.Workers GROUP BY DEPT_ID
            ) w ON w.DEPT_ID = d.DEPT_ID
            LEFT JOIN (
                SELECT DEPT_ID, COUNT(*) AS GoodsCount
                FROM dbo.Goods GROUP BY DEPT_ID
            ) g ON g.DEPT_ID = d.DEPT_ID
            ORDER BY d.DEPT_ID
            """,
        )
        workers = fetch_rows(
            cursor,
            """
            SELECT w.WORKERS_ID, w.NAME, w.ADDRESS, w.INFORMATION,
                   d.NAME AS DepartmentName
            FROM dbo.Workers w
            LEFT JOIN dbo.Departments d ON d.DEPT_ID = w.DEPT_ID
            ORDER BY w.WORKERS_ID
            """,
        )
        goods = fetch_rows(
            cursor,
            """
            SELECT g.GOOD_ID, g.NAME, g.PRICE, g.QUANTITY, g.PRODUCER,
                   d.NAME AS DepartmentName, g.DESCRIPTION
            FROM dbo.Goods g
            LEFT JOIN dbo.Departments d ON d.DEPT_ID = g.DEPT_ID
            ORDER BY g.GOOD_ID
            """,
        )
        sales = fetch_rows(
            cursor,
            """
            SELECT s.SALE_ID, s.CHECK_NO, s.DATE_SALE, s.QUANTITY,
                   g.NAME AS ProductName
            FROM dbo.Sales s
            JOIN dbo.Goods g ON g.GOOD_ID = s.GOOD_ID
            ORDER BY s.DATE_SALE DESC, s.SALE_ID DESC
            """,
        )
        scalar_result = cursor.execute(
            "SELECT dbo.count_goods(?) AS GoodsBelowPrice", price_limit
        ).fetchone()[0]
        best_sellers = fetch_rows(
            cursor,
            "SELECT ProductName FROM dbo.BestSellingGoods(?)",
            (worker_name,),
        )
        return departments, workers, goods, sales, scalar_result, best_sellers
    finally:
        connection.close()


@app.get("/")
def index():
    error = None
    try:
        price_limit = float(request.args.get("price_limit", "100"))
        if price_limit < 0:
            raise ValueError("Ціна не може бути від’ємною.")
        worker_name = request.args.get("worker_name", "Ivan").strip()
        data = load_page_data(price_limit, worker_name)
    except ValueError as exc:
        error = str(exc)
        price_limit = 100
        worker_name = "Ivan"
        data = ([], [], [], [], None, [])
    except (pyodbc.Error, FileNotFoundError, KeyError) as exc:
        error = database_error_message(exc)
        data = ([], [], [], [], None, [])

    departments, workers, goods, sales, scalar_result, best_sellers = data
    return render_template(
        "index.html",
        departments=departments,
        workers=workers,
        goods=goods,
        sales=sales,
        scalar_result=scalar_result,
        best_sellers=best_sellers,
        price_limit=price_limit,
        worker_name=worker_name,
        error=error,
    )


@app.post("/actions")
def actions():
    action = request.form.get("action")
    connection = None
    try:
        connection = get_connection()
        cursor = connection.cursor()
        if action == "register_sale":
            good_id = int(request.form.get("good_id", ""))
            check_no = int(request.form.get("check_no", ""))
            quantity = int(request.form.get("quantity", ""))
            if good_id <= 0 or check_no <= 0 or not 1 <= quantity <= 32767:
                raise ValueError("ID товару, номер чека та кількість мають бути додатними.")
            previous_sale_id = cursor.execute(
                "SELECT COALESCE(MAX(SALE_ID), 0) FROM dbo.Sales"
            ).fetchone()[0]
            cursor.execute(
                "EXEC dbo.usr_ins_sale @GoodId=?, @Check_no=?, @Quantity=?",
                good_id,
                check_no,
                quantity,
            )
            inserted = cursor.execute(
                """
                SELECT COUNT(*) FROM dbo.Sales
                WHERE SALE_ID > ? AND CHECK_NO = ? AND GOOD_ID = ? AND QUANTITY = ?
                """,
                previous_sale_id,
                check_no,
                good_id,
                quantity,
            ).fetchone()[0]
            connection.commit()
            if inserted:
                flash("Продаж додано процедурою dbo.usr_ins_sale. Дані оновлено.", "success")
            else:
                flash("Процедуру виконано, але продаж не додано: товар відсутній.", "error")
        elif action == "demo_exception":
            cursor.execute("EXEC dbo.usp_demo_user_exception")
            connection.commit()
            flash("Процедура завершилася без очікуваного виключення.", "error")
        else:
            flash("Невідома дія.", "error")
    except ValueError as exc:
        flash(f"Перевірте введені параметри: {exc}", "error")
    except (pyodbc.Error, FileNotFoundError, KeyError) as exc:
        if connection is not None:
            connection.rollback()
        flash(database_error_message(exc), "error")
    finally:
        if connection is not None:
            connection.close()
    return redirect(
        url_for(
            "index",
            price_limit=request.form.get("price_limit", "100"),
            worker_name=request.form.get("worker_name", "Ivan"),
        )
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
