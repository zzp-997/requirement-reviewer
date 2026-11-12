"""Vercel entrypoint. No schema creation, migration, or model calls at import."""
import os
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse
from .web import create_app
from .storage import cloud_storage

app = create_app()


@app.middleware('http')
async def cloud_configuration(request, call_next):
    if os.environ.get('VERCEL') and (not cloud_storage() or not os.environ.get('DATABASE_URL')):
        return JSONResponse({'error': {'code': 'DEPLOYMENT_NOT_READY',
            'message': '云端存储尚未配置完成。', 'modelRequests': 0,
            'generationRequests': 0, 'rerankRequests': 0}}, status_code=503)
    # The platform terminates TLS; validate same-origin against the actual Host,
    # not an arbitrary forwarded-host supplied by a client.
    origin = request.headers.get('origin')
    if origin and os.environ.get('VERCEL'):
        parsed = urlsplit(origin)
        host = request.headers.get('host', '')
        if parsed.netloc != host or parsed.scheme != 'https':
            return JSONResponse({'error': {'code': 'ORIGIN_REJECTED',
                'message': '请从当前工作台发起操作。', 'modelRequests': 0,
                'generationRequests': 0, 'rerankRequests': 0}}, status_code=403)
        request.scope['scheme'] = 'https'
    return await call_next(request)


@app.get('/api/rag/health')
def health():
    from .rag.pg_store import DatabaseSettings, PGVectorStore, StoreError
    try:
        with PGVectorStore(DatabaseSettings.load()).connection() as db:
            ready = all(db.execute('SELECT to_regclass(%s)', ('rag_learning.' + table,)).fetchone()[0]
                for table in ('application_files','documents','document_versions',
                              'active_document_versions','embedding_sets','document_chunks'))
        return JSONResponse({'ready': bool(ready), 'storage': 'postgres' if cloud_storage() else 'local',
            'modelRequests': 0, 'generationRequests': 0, 'rerankRequests': 0},
            status_code=200 if ready else 503, headers={'Cache-Control':'no-store'})
    except StoreError:
        return JSONResponse({'ready': False, 'message':'数据库暂不可用。',
            'modelRequests': 0, 'generationRequests': 0, 'rerankRequests': 0}, status_code=503)
