"""Command-line tools: database setup, data import and coverage runs.

Run from the backend folder:  python -m app.cli <command> --help
"""
import argparse
import getpass
import json
import os
import sys
import time

from sqlalchemy import func, select

from .config import BACKEND_DIR, get_settings
from .db import SessionLocal
from .models import User


def cmd_init_db(_args) -> None:
    from alembic import command
    from alembic.config import Config
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")
    with SessionLocal() as db:
        from .services.network import get_config
        get_config(db)
    print("Database is up to date.")


def cmd_create_user(args) -> None:
    from .security import hash_password
    email = (args.email or os.environ.get("ADMIN_EMAIL") or input("Email: ")).strip().lower()
    password = args.password or os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password (min 8 chars): ")
    if len(password) < 8:
        sys.exit("Password must be at least 8 characters")
    with SessionLocal() as db:
        u = db.scalars(select(User).where(func.lower(User.email) == email)).first()
        if u:
            if not args.update:
                print(f"User {email} already exists (use --update to reset password/role).")
                return
            u.password_hash, u.role, u.is_active = hash_password(password), args.role, True
        else:
            db.add(User(email=email, full_name=args.name or email.split("@")[0], role=args.role,
                        password_hash=hash_password(password)))
        db.commit()
    print(f"User {email} ready with role {args.role}.")


def cmd_import_roads(args) -> None:
    from .services.network import import_roads
    t = time.time()
    with SessionLocal() as db:
        meta = import_roads(db, args.osm_file, detail=args.detail,
                            coverage_classes=tuple(args.coverage_classes.split(",")), segment_km=args.segment_km)
    print(json.dumps(meta, indent=2))
    print(f"Done in {time.time() - t:.1f}s. Coverage runs were reset; run: python -m app.cli run-coverage")


def cmd_import_districts(args) -> None:
    from .services import districts
    from .services.network import assign_districts
    with SessionLocal() as db:
        n = districts.load_geojson(db, args.geojson, args.name_field)
        print(f"Loaded {n} districts.", assign_districts(db))


def cmd_import_hospitals(args) -> None:
    from .services import hospitals_io
    with SessionLocal() as db:
        if args.csv:
            res = hospitals_io.import_csv_file(db, args.csv)
        else:
            res = hospitals_io.import_osm_hospitals(db, args.osm)
    print(json.dumps(res, indent=2))
    if isinstance(res.get("errors"), list) and res["errors"]:
        sys.exit(1)


def cmd_run_coverage(_args) -> None:
    from .models import CoverageRun
    from .services import coverage
    with SessionLocal() as db:
        run = coverage.create_run(db, None)
    t = time.time()
    coverage.execute_run(run.id)
    with SessionLocal() as db:
        run = db.get(CoverageRun, run.id)
        if run.status != "completed":
            sys.exit(f"Coverage run failed: {run.error}")
        print(json.dumps(run.summary["overall"], indent=2))
        print(f"Run {run.id} completed in {time.time() - t:.1f}s")


def cmd_seed_demo(args) -> None:
    from .demo import write_demo_files
    from .services import districts, hospitals_io
    from .services.coverage import create_run, execute_run
    from .services.network import assign_districts, import_roads
    files = write_demo_files(get_settings().data_dir / "demo")
    with SessionLocal() as db:
        districts.load_geojson(db, files["districts"])
        import_roads(db, files["osm"], detail="main")
        res = hospitals_io.import_csv_file(db, files["hospitals"])
        assign_districts(db)
        run = create_run(db, None)
    execute_run(run.id)
    from .models import CoverageRun
    with SessionLocal() as db:
        run = db.get(CoverageRun, run.id)
        if run.status != "completed":
            sys.exit(f"Demo loaded but coverage run {run.id} failed: {run.error}")
        overall = run.summary["overall"]
    print(f"Demo region loaded (FICTIONAL data): hospitals created={res['created']} updated={res['updated']}; "
          f"coverage run {run.id}: {overall['coverage_pct']}% of {overall['total_km']} km within the golden hour.")


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="python -m app.cli", description="GoldenHour admin tools")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init-db", help="Create/upgrade database tables").set_defaults(fn=cmd_init_db)

    u = sub.add_parser("create-user", help="Create a user (reads ADMIN_EMAIL/ADMIN_PASSWORD if not given)")
    u.add_argument("--email"); u.add_argument("--password"); u.add_argument("--name")
    u.add_argument("--role", default="admin", choices=["admin", "dispatcher", "planner"])
    u.add_argument("--update", action="store_true", help="Reset password and role if the user exists")
    u.set_defaults(fn=cmd_create_user)

    r = sub.add_parser("import-roads", help="Build routing graph + highway segments from an OSM file")
    r.add_argument("osm_file")
    r.add_argument("--detail", choices=["main", "full"], default="main",
                   help="main = motorway..tertiary (recommended for a state); full adds local roads")
    r.add_argument("--coverage-classes", default="motorway,trunk,primary",
                   help="Road classes sampled for coverage (comma-separated OSM highway values)")
    r.add_argument("--segment-km", type=float, default=1.0)
    r.set_defaults(fn=cmd_import_roads)

    d = sub.add_parser("import-districts", help="Load district boundaries from GeoJSON")
    d.add_argument("geojson"); d.add_argument("--name-field", default="district")
    d.set_defaults(fn=cmd_import_districts)

    h = sub.add_parser("import-hospitals", help="Import hospitals from the CSV template or an OSM file")
    g = h.add_mutually_exclusive_group(required=True)
    g.add_argument("--csv"); g.add_argument("--osm")
    h.set_defaults(fn=cmd_import_hospitals)

    sub.add_parser("run-coverage", help="Compute a new coverage run").set_defaults(fn=cmd_run_coverage)
    sub.add_parser("seed-demo", help="Load the fictional demo region").set_defaults(fn=cmd_seed_demo)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
