"""Điều phối bootstrap và chuyển tiếp qua entrypoint chính thức của Odoo."""

import os
import re
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg2
from psycopg2 import sql

from project import CUSTOM_ADDON, CUSTOM_ADDONS, MODULES, READY_KEY


ROOT = Path(__file__).resolve().parent.parent
ENTRYPOINT = "/entrypoint.sh"
MARKER = "Vinamilk Shop EC213 / bootstrap v1"


def connection(database):
    return psycopg2.connect(
        host=os.environ["HOST"], port=os.environ["PORT"], user=os.environ["USER"],
        password=os.environ["PASSWORD"], dbname=database, connect_timeout=5,
    )


def ensure_project_db(cursor, database, create=False):
    cursor.execute(
        "SELECT shobj_description(oid, 'pg_database') FROM pg_database WHERE datname = %s",
        (database,),
    )
    entry = cursor.fetchone()
    if entry:
        if entry[0] != MARKER:
            sys.exit(f"Database {database} đã tồn tại và không có dấu nhận diện dự án Odoo Vinamilk.")
    elif create:
        cursor.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0 ENCODING 'UTF8'").format(
            sql.Identifier(database)
        ))
        cursor.execute(sql.SQL("COMMENT ON DATABASE {} IS {}").format(
            sql.Identifier(database), sql.Literal(MARKER)
        ))
    else:
        sys.exit(f"Database {database} chưa được tạo. Hãy chạy service bootstrap.")


def ready(database):
    with closing(connection(database)) as db, db.cursor() as cursor:
        cursor.execute("SELECT to_regclass('public.ir_config_parameter')")
        if cursor.fetchone()[0] is None:
            return False
        cursor.execute("SELECT value FROM ir_config_parameter WHERE key = %s", (READY_KEY,))
        return bool(cursor.fetchone())


def modules_installed(database, modules=MODULES):
    with closing(connection(database)) as db, db.cursor() as cursor:
        cursor.execute("SELECT to_regclass('public.ir_module_module')")
        if cursor.fetchone()[0] is None:
            return False
        cursor.execute(
            "SELECT count(*) FROM ir_module_module WHERE name = ANY(%s) AND state = 'installed'",
            (list(modules),),
        )
        return cursor.fetchone()[0] == len(modules)


def config_file(folder, database):
    master = os.environ["ODOO_MASTER_PASSWORD"]
    pg_password = os.environ["PASSWORD"]
    for name, value in (("ODOO_MASTER_PASSWORD", master), ("POSTGRES_PASSWORD", pg_password)):
        if not re.fullmatch(r"[A-Za-z0-9]{16,}", value):
            sys.exit(f"{name} cần tối thiểu 16 ký tự chữ hoặc số.")
    if master == pg_password:
        sys.exit("ODOO_MASTER_PASSWORD và POSTGRES_PASSWORD phải khác nhau.")
    source = (ROOT / "config" / "odoo.conf").read_text()
    path = Path(folder) / "odoo.conf"
    path.touch(mode=0o600)
    path.write_text(
        f"{source.rstrip()}\nadmin_passwd = {master}\ndb_name = {database}\n"
        f"dbfilter = ^{database}$\n"
    )
    return path


def run_shell(config, database, script):
    script_path = ROOT / "scripts" / script
    command = (
        f"import sys; sys.path.insert(0, {str(script_path.parent)!r})\n"
        f"exec(compile(open({str(script_path)!r}, 'rb').read(), {str(script_path)!r}, 'exec'))\n"
    )
    subprocess.run(
        [ENTRYPOINT, "odoo", "shell", "-c", str(config), "-d", database, "--no-http"],
        input=command, text=True, check=True,
    )


def archive_command(config, database, verb, path):
    subprocess.run(
        ["odoo", "db", "-c", str(config), "--db_host", os.environ["HOST"],
         "--db_port", os.environ["PORT"], "--db_user", os.environ["USER"],
         "--db_password", os.environ["PASSWORD"], *verb, database, str(path)],
        check=True,
    )


def snapshot(config, database, mode, cursor):
    from zipfile import ZipFile

    filename = os.environ.get("VINAMILK_SNAPSHOT", "vinamilk-baseline.zip")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+\.zip", filename):
        sys.exit("VINAMILK_SNAPSHOT cần là tên tệp .zip không chứa đường dẫn.")
    path = Path("/archive") / filename
    if not path.parent.is_dir():
        sys.exit("Thiếu mount /archive của thư mục backups.")
    if mode == "backup":
        ensure_project_db(cursor, database)
        if not ready(database):
            sys.exit("Chỉ sao lưu database Vinamilk đã nhập hoàn tất.")
        if path.exists() or path.with_suffix(".partial").exists():
            sys.exit("Bản sao lưu đã tồn tại. Chọn VINAMILK_SNAPSHOT khác.")
        with path.with_suffix(".partial").open("xb"):
            pass
        archive_command(config, database, ["dump"], path.with_suffix(".partial"))
        path.with_suffix(".partial").rename(path)
        print(f"Đã tạo {filename} gồm database và filestore.", flush=True)
        return

    if not os.environ.get("VINAMILK_COMPOSE_PROJECT", "").startswith("vinamilk-odoo-lab-"):
        sys.exit("Chỉ phục hồi vào project thử riêng vinamilk-odoo-lab-*.")
    cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,))
    if cursor.fetchone() or (Path("/var/lib/odoo/filestore") / database).exists():
        sys.exit("Database hoặc filestore đích đã tồn tại. Chọn project thử mới.")
    with ZipFile(path) as archive:
        names = archive.namelist()
        if "dump.sql" not in names or not any(name.startswith("filestore/") for name in names):
            sys.exit("Bản sao thiếu database hoặc filestore.")
    archive_command(config, database, ["load", "--neutralize"], path)
    cursor.execute(sql.SQL("COMMENT ON DATABASE {} IS {}").format(
        sql.Identifier(database), sql.Literal(MARKER),
    ))
    print("Đã phục hồi bản sao đã vô hiệu hóa các tác vụ bên ngoài.", flush=True)


def lock_database(cursor, database):
    cursor.execute("SELECT pg_try_advisory_lock(967021, hashtext(%s))", (database,))
    if not cursor.fetchone()[0]:
        sys.exit(f"Đã có thao tác bảo trì đang chạy trên {database}.")


def customize(config, database, update):
    for relative in (
        *(f"addons/{addon}/__manifest__.py" for addon in CUSTOM_ADDONS),
        "oca/helpdesk_mgmt/__manifest__.py",
        "oca/helpdesk_mgmt_sale/__manifest__.py",
    ):
        if not (ROOT / relative).is_file():
            sys.exit(f"Thiếu {relative}. Chạy deps.cmd rồi khởi tạo lại container.")
    installed_list = [addon for addon in CUSTOM_ADDONS if modules_installed(database, (addon,))]
    missing_list = [addon for addon in CUSTOM_ADDONS if addon not in installed_list]
    if update and installed_list:
        subprocess.run(
            [ENTRYPOINT, "odoo", "-c", str(config), "-d", database, "--no-http",
             "--stop-after-init", "--without-demo=all", "-u", ",".join(installed_list)],
            check=True,
        )
    if missing_list:
        subprocess.run(
            [ENTRYPOINT, "odoo", "-c", str(config), "-d", database, "--no-http",
             "--stop-after-init", "--without-demo=all", "-i", ",".join(missing_list)],
            check=True,
        )
    run_shell(config, database, "migrate_helpdesk.py")
    run_shell(config, database, "migrate_customer_value.py")
    run_shell(config, database, "migrate_stage2.py")


def bootstrap(cursor, config, database):
    from source import Source, SourceError

    lock_database(cursor, database)
    if not os.environ["TEAM_ADMIN_PASSWORD"] or len(os.environ["STAFF_PASSWORD"]) < 8:
        sys.exit("Điền TEAM_ADMIN_PASSWORD và STAFF_PASSWORD (ít nhất 8 ký tự) trong .env.")
    if os.environ["STAFF_PASSWORD"] in {
        os.environ["TEAM_ADMIN_PASSWORD"], os.environ["PASSWORD"], os.environ["ODOO_MASTER_PASSWORD"],
    }:
        sys.exit("STAFF_PASSWORD phải khác các mật khẩu còn lại.")
    try:
        Source("/input/source.xlsx", "/input/images").report()
    except SourceError as exc:
        sys.exit(str(exc))
    ensure_project_db(cursor, database, create=True)
    first_import = not ready(database)
    if first_import and not modules_installed(database):
        lang = os.environ["ODOO_LANG"]
        if not re.fullmatch(r"[a-z]{2}_[A-Z]{2}", lang):
            sys.exit("ODOO_LANG không hợp lệ. Ví dụ vi_VN hoặc en_US.")
        subprocess.run(
            [ENTRYPOINT, "odoo", "-c", str(config), "-d", database, "--no-http",
             "--stop-after-init", "--without-demo=all", f"--load-language={lang}",
             "-i", ",".join(MODULES)],
            check=True,
        )
    run_shell(config, database, "import_odoo.py")
    customize(config, database, update=False)


def main():
    mode = sys.argv[1] if len(sys.argv) == 2 else None
    if mode == "source":
        os.execv(sys.executable, [sys.executable, str(ROOT / "scripts" / "source.py")])
    if mode == "check-login":
        os.execv(sys.executable, [sys.executable, str(ROOT / "scripts" / "check_login.py")])
    scripts = {
        "verify": "verify_odoo.py", "baseline": "baseline.py", "verify-helpdesk": "verify_helpdesk.py",
        "test-helpdesk": "test_helpdesk.py", "verify-workflow": "verify_workflow.py",
        "verify-reports": "verify_reports.py",
        "verify-customer-value": "verify_customer_value.py",
        "verify-stage2": "verify_stage2.py",
    }
    if mode not in (*scripts, "web", "bootstrap", "backup", "restore", "upgrade", "test-addons"):
        sys.exit("Chọn web, bootstrap, source, verify, check-login, baseline, backup, restore, upgrade hoặc test-addons.")
    database = os.environ["ODOO_DB_NAME"]
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", database) or database in {"postgres", "template0", "template1"}:
        sys.exit("ODOO_DB_NAME không hợp lệ. Dùng chữ thường, số hoặc dấu gạch dưới, bắt đầu bằng chữ.")
    with TemporaryDirectory(prefix="vinamilk-odoo-") as folder:
        config = config_file(folder, database)
        with closing(connection("postgres")) as control:
            control.autocommit = True
            with control.cursor() as cursor:
                if mode == "bootstrap":
                    bootstrap(cursor, config, database)
                    return
                if mode in ("backup", "restore"):
                    snapshot(config, database, mode, cursor)
                    return
                ensure_project_db(cursor, database)
                if mode == "upgrade":
                    if not ready(database):
                        sys.exit("Database chưa nhập dữ liệu nền.")
                    lock_database(cursor, database)
                    customize(config, database, update=True)
                    return
        if not ready(database):
            sys.exit(f"Database {database} chưa nhập dữ liệu xong. Chạy lại bootstrap.")
        if mode == "test-addons":
            if not os.environ.get("VINAMILK_COMPOSE_PROJECT", "").startswith("vinamilk-odoo-lab-"):
                sys.exit("Chỉ chạy test-addons trên project thử riêng vinamilk-odoo-lab-*.")
            subprocess.run(
                [ENTRYPOINT, "odoo", "-c", str(config), "-d", database,
                 "--stop-after-init", "--without-demo=all", "--test-enable",
                 "--test-tags", ",".join(f"/{addon}" for addon in CUSTOM_ADDONS)],
                check=True,
            )
            return
        if mode in scripts:
            run_shell(config, database, scripts[mode])
        else:
            # Odoo nhận tín hiệu dừng trực tiếp khi chạy như tiến trình chính của container.
            os.execv(ENTRYPOINT, [ENTRYPOINT, "odoo", "-c", str(config)])


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        # Không log toàn bộ dòng lệnh từ Odoo hoặc biến cấu hình.
        sys.exit(f"Odoo dừng với mã {exc.returncode}. Xem lỗi chi tiết ở trên.")
    except psycopg2.Error as exc:
        sys.exit(f"Không thao tác được với PostgreSQL: {exc.pgerror or exc}")
