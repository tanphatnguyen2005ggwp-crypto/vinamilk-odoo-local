"""Run Odoo or back up/restore its database and filestore."""
import configparser
import os
import re
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import psycopg2
from psycopg2 import sql
from project import READY_KEY

ROOT = Path(__file__).resolve().parent.parent
ENTRYPOINT = "/entrypoint.sh"
MARKER = "Vinamilk Shop EC213 / bootstrap v1"


def connection(database):
    return psycopg2.connect(host=os.environ["HOST"], port=os.environ["PORT"],
        user=os.environ["USER"], password=os.environ["PASSWORD"], dbname=database, connect_timeout=5)


def ensure_project_db(cursor, database):
    cursor.execute("SELECT shobj_description(oid, 'pg_database') FROM pg_database WHERE datname = %s", (database,))
    row = cursor.fetchone()
    if not row:
        sys.exit(f"Database {database} chưa tồn tại. Phục hồi bản sao trước khi chạy Odoo.")
    if row[0] != MARKER:
        sys.exit(f"Database {database} không có dấu nhận diện dự án Odoo Vinamilk.")


def ready(database):
    with closing(connection(database)) as db, db.cursor() as cursor:
        cursor.execute("SELECT to_regclass('public.ir_config_parameter')")
        if cursor.fetchone()[0] is None:
            return False
        cursor.execute("SELECT value FROM ir_config_parameter WHERE key = %s", (READY_KEY,))
        return bool(cursor.fetchone())


def config_file(folder, database):
    master, password = os.environ["ODOO_MASTER_PASSWORD"], os.environ["PASSWORD"]
    for name, value in (("ODOO_MASTER_PASSWORD", master), ("POSTGRES_PASSWORD", password)):
        if not re.fullmatch(r"[A-Za-z0-9]{16,}", value):
            sys.exit(f"{name} cần tối thiểu 16 ký tự chữ hoặc số.")
    if master == password:
        sys.exit("ODOO_MASTER_PASSWORD và POSTGRES_PASSWORD phải khác nhau.")
    path = Path(folder) / "odoo.conf"
    path.touch(mode=0o600)
    config = configparser.ConfigParser(interpolation=None)
    config.read(ROOT / "config" / "odoo.conf", encoding="utf-8")
    config.set("options", "admin_passwd", master)
    config.set("options", "db_name", database)
    config.set("options", "dbfilter", f"^{database}$")
    with path.open("w", encoding="utf-8") as output:
        config.write(output)
    return path


def archive_command(config, database, verb, path):
    subprocess.run(["odoo", "db", "-c", str(config), "--db_host", os.environ["HOST"],
        "--db_port", os.environ["PORT"], "--db_user", os.environ["USER"],
        "--db_password", os.environ["PASSWORD"], *verb, database, str(path)], check=True)


def snapshot(config, database, mode, cursor):
    filename = os.environ.get("VINAMILK_SNAPSHOT", "vinamilk-backup.zip")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+\.zip", filename):
        sys.exit("VINAMILK_SNAPSHOT cần là tên .zip không chứa đường dẫn.")
    path = Path("/archive") / filename
    if not path.parent.is_dir():
        sys.exit("Cần mount thư mục chứa bản sao vào /archive.")
    if mode == "backup":
        ensure_project_db(cursor, database)
        if not ready(database):
            sys.exit("Chỉ sao lưu database Vinamilk đã nạp hoàn tất.")
        partial = path.with_suffix(".partial")
        if path.exists() or partial.exists():
            sys.exit("Bản sao đã tồn tại. Chọn VINAMILK_SNAPSHOT khác.")
        with partial.open("xb"):
            pass
        archive_command(config, database, ["dump"], partial)
        partial.rename(path)
        print(f"Đã tạo {filename} gồm database và filestore.", flush=True)
        return
    if not os.environ.get("VINAMILK_COMPOSE_PROJECT", "").startswith("vinamilk-odoo-lab-"):
        sys.exit("Chỉ phục hồi vào project mới vinamilk-odoo-lab-*.")
    cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,))
    if cursor.fetchone() or (Path("/var/lib/odoo/filestore") / database).exists():
        sys.exit("Database hoặc filestore đích đã tồn tại. Chọn project thử mới.")
    with ZipFile(path) as archive:
        names = archive.namelist()
        if "dump.sql" not in names or not any(name.startswith("filestore/") for name in names):
            sys.exit("Bản sao thiếu database hoặc filestore.")
    archive_command(config, database, ["load", "--neutralize"], path)
    cursor.execute(sql.SQL("COMMENT ON DATABASE {} IS {}").format(sql.Identifier(database), sql.Literal(MARKER)))
    print("Đã phục hồi bản sao đã vô hiệu hóa tác vụ bên ngoài.", flush=True)


def main():
    mode = sys.argv[1] if len(sys.argv) == 2 else None
    if mode not in ("web", "backup", "restore"):
        sys.exit("Chọn web, backup hoặc restore.")
    database = os.environ["ODOO_DB_NAME"]
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", database) or database in {"postgres", "template0", "template1"}:
        sys.exit("ODOO_DB_NAME không hợp lệ.")
    with TemporaryDirectory(prefix="vinamilk-odoo-") as folder:
        config = config_file(folder, database)
        with closing(connection("postgres")) as control:
            control.autocommit = True
            with control.cursor() as cursor:
                if mode in ("backup", "restore"):
                    snapshot(config, database, mode, cursor)
                    return
                ensure_project_db(cursor, database)
        if not ready(database):
            sys.exit(f"Database {database} chưa có dữ liệu nền Vinamilk.")
        os.execv(ENTRYPOINT, [ENTRYPOINT, "odoo", "-c", str(config)])


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        # Do not echo the subprocess command, which contains DB credentials.
        sys.exit(f"Odoo dừng với mã {error.returncode}.")
    except psycopg2.Error as error:
        sys.exit(f"Không thao tác được với PostgreSQL: {error.pgerror or error}")
