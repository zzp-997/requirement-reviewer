"""项目内PostgreSQL的启动、停止与首次初始化；不注册系统服务。"""
import argparse
import os
from pathlib import Path
import secrets
import subprocess
import sys

from dotenv import dotenv_values, set_key
import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
BIN = ROOT / '.tools/postgres/Library/bin'
DATA = ROOT / '.artifacts/postgres/data'
LOG = ROOT / '.artifacts/postgres/server.log'


def run_tool(name, args, timeout=90, capture=False):
    program = BIN / (name + '.exe')
    if not program.is_file():
        raise ValueError('项目内PostgreSQL运行文件尚未安装，请查看第三课安装记录。')
    environment = {**os.environ, 'PATH': str(BIN) + os.pathsep + os.environ.get('PATH', '')}
    return subprocess.run([str(program), *map(str, args)], env=environment, timeout=timeout,
                          creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
                          capture_output=capture)


def start():
    if not (DATA / 'PG_VERSION').exists():
        raise ValueError('数据库尚未初始化，请先运行npm run pg:setup。')
    if run_tool('pg_ctl', ['status', '-D', DATA], capture=True).returncode == 0:
        print('项目数据库已运行：127.0.0.1:5433。')
        return
    LOG.parent.mkdir(parents=True, exist_ok=True)
    result = run_tool('pg_ctl', ['start', '-D', DATA, '-l', LOG, '-o', '-h 127.0.0.1 -p 5433', '-w', '-t', '30'])
    if result.returncode:
        raise ValueError('PostgreSQL未启动，请检查.artifacts/postgres/server.log及5433端口占用。')


def setup():
    path = ROOT / '.env'
    values = dotenv_values(path)
    if not (DATA / 'PG_VERSION').exists():
        if DATA.exists() and any(DATA.iterdir()):
            raise ValueError('数据库目录非空且没有PG_VERSION，拒绝覆盖。')
        values = {**values, 'PGHOST': '127.0.0.1', 'PGPORT': '5433', 'PGDATABASE': 'rag_learning',
                  'PGUSER': 'rag_local', 'PGPASSWORD': values.get('PGPASSWORD') or secrets.token_urlsafe(24)}
        for name in ('PGHOST', 'PGPORT', 'PGDATABASE', 'PGUSER', 'PGPASSWORD'):
            set_key(str(path), name, values[name], quote_mode='always')
        DATA.parent.mkdir(parents=True, exist_ok=True)
        password_file = DATA.parent / 'init-password.tmp'
        password_file.write_text(values['PGPASSWORD'], encoding='utf-8')
        try:
            result = run_tool('initdb', ['-D', DATA, '-U', 'rag_local', '--encoding=UTF8', '--locale=C',
                               '--auth=scram-sha-256', '--pwfile', password_file])
            if result.returncode:
                raise ValueError('数据库初始化失败，未覆盖已有目录。')
        finally:
            password_file.unlink(missing_ok=True)
    values = dotenv_values(path)
    start()
    try:
        with psycopg.connect(host='127.0.0.1', port=5433, dbname='postgres', user=values.get('PGUSER', 'rag_local'),
                             password=values.get('PGPASSWORD'), connect_timeout=5, autocommit=True) as connection:
            if not connection.execute('SELECT 1 FROM pg_database WHERE datname=%s', ('rag_learning',)).fetchone():
                connection.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier('rag_learning')))
        print('本机数据库已准备：rag_learning；密码仅保存在本机.env，不输出。')
    except psycopg.Error:
        raise ValueError('服务已启动，但数据库创建或连接未完成；请核对本机.env配置。') from None


def main(argv=None):
    parser = argparse.ArgumentParser(description='管理本项目的本机PostgreSQL实例，不修改系统服务。')
    parser.add_argument('action', choices=('setup', 'start', 'stop', 'status'))
    action = parser.parse_args(argv).action
    try:
        if action == 'setup':
            setup()
        elif action == 'start':
            start()
        elif action == 'status':
            if not (DATA / 'PG_VERSION').exists():
                print('数据库尚未初始化。')
            else:
                running = run_tool('pg_ctl', ['status', '-D', DATA], capture=True).returncode == 0
                print('项目数据库正在运行：127.0.0.1:5433。' if running else '项目数据库已停止。')
        else:
            if (DATA / 'PG_VERSION').exists() and run_tool('pg_ctl', ['status', '-D', DATA], capture=True).returncode == 0:
                if run_tool('pg_ctl', ['stop', '-D', DATA, '-m', 'fast', '-w', '-t', '30']).returncode:
                    raise ValueError('数据库停止未完成，请检查服务日志。')
            print('项目数据库已停止。')
        return 0
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        print(str(error) if isinstance(error, ValueError) else '本机PostgreSQL工具执行失败或超时。', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
