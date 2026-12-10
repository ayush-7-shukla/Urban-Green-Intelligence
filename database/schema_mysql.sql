"""
Create the urban_green database and all its tables/views (runs schema_mysql.sql). Use this instead of MySQL Workbench.

    PowerShell:  $env:DATABASE_URL = "mysql://root:YOURPASSWORD@localhost:3306/urban_green"
                 python ../database/apply_schema_mysql.py        (from the ml folder; needs: pip install pymysql)

Safe to run again. If the password contains @ write it as %40.
"""
import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

import pymysql
from pymysql.constants import CLIENT

dsn = os.environ.get("DATABASE_URL")
if not dsn:
    sys.exit('Set DATABASE_URL first, e.g.  $env:DATABASE_URL = "mysql://root:password@localhost:3306/urban_green"')
u = urlparse(dsn)
con = pymysql.connect(host=u.hostname or "localhost", port=u.port or 3306, user=unquote(u.username or ""),
                      password=unquote(u.password or ""), charset="utf8mb4", autocommit=True,
                      client_flag=CLIENT.MULTI_STATEMENTS)            # no database yet: the script creates it
sql = (Path(__file__).with_name("schema_mysql.sql")).read_text(encoding="utf-8")
with con.cursor() as cur:
    cur.execute(sql)
    while cur.nextset():
        pass
    cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='urban_green' AND table_type='BASE TABLE'")
    tables = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='urban_green' AND table_type='VIEW'")
    views = cur.fetchone()[0]
con.close()
print(f"Database 'urban_green' is ready: {tables} tables, {views} views.")