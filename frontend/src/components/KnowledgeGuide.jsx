import { useState } from 'react';
import { useWorkbench } from '../lib/context.js';
import { PresenceReveal } from '../lib/motion.jsx';
import { Button, Notice } from './ui.jsx';

const titles = {
  database_unavailable: '数据库暂未连接',
  storage_uninitialized: '先准备知识库存储',
  empty: '从第一份规范开始',
  all_disabled: '先恢复一份规范',
  attention: '知识库需要检查',
};
export default function KnowledgeGuide() {
  const { setup, reloadKnowledge, navigate, task, openGuide } = useWorkbench();
  const [storageHelp, setStorageHelp] = useState(false);
  const state = setup.error ? 'error' : setup.data?.state;
  if (!state) return null;
  if (state === 'ready') return null;
  return (
    <section className="knowledge-guide" aria-label="知识库使用引导" data-testid="knowledge-guide">
      <Notice tone={state === 'empty' || state === 'all_disabled' ? 'warning' : 'danger'}>
        <strong>{titles[state] || '暂时无法确认知识库状态'}</strong>
        <p className="mt-2">
          {setup.error ? '状态读取失败，请检查服务后手动刷新。' : setup.data.message}
        </p>
        <div className="flex flex-wrap gap-3 mt-4">
          {state === 'empty' ? (
            <Button
              variant="primary"
              disabled={!!task.busy}
              onClick={() => navigate('knowledge', 'upload')}
            >
              上传首份规范
            </Button>
          ) : state === 'all_disabled' ? (
            <Button
              variant="primary"
              disabled={!!task.busy}
              onClick={() => navigate('knowledge', 'catalog')}
            >
              选择要恢复的规范
            </Button>
          ) : (
            <Button onClick={() => setStorageHelp((v) => !v)} aria-expanded={storageHelp}>
              查看存储检查步骤
            </Button>
          )}
          <Button disabled={setup.loading || !!task.busy} onClick={reloadKnowledge}>
            重新检查状态
          </Button>
          <Button onClick={() => openGuide()}>查看完整操作流程</Button>
        </div>
        {state === 'empty' && <p className="footnote">上传规范后即可开始问答与评审。</p>}
        {state === 'all_disabled' && <p className="footnote">恢复后可继续使用原有规范。</p>}
        <PresenceReveal show={storageHelp}>
          {import.meta.env.VITE_WORKSPACE_MODE === 'cloud' ? (
            <p className="mt-4 text-sm">
              请在部署项目中检查 Neon 数据库连接和服务端环境变量，再重新检查状态。
            </p>
          ) : (
            <div className="mt-4 space-y-2">
              <p>
                在项目终端执行 <code>npm run pg:status</code> 检查，已有数据库未启动时执行{' '}
                <code>npm run pg:start</code>。
              </p>
              {state === 'storage_uninitialized' && (
                <p>
                  确认是新安装后，依次执行 <code>npm run rag:store -- init</code> 和{' '}
                  <code>npm run rag:catalog -- migrate</code>，再返回检查。
                </p>
              )}
              <p>
                首次准备本机数据库或已有数据登记异常时，请按README的存储说明核对；凭证只在服务端本机.env配置。
              </p>
              <p className="footnote">此处只显示步骤，不执行命令，不初始化或迁移数据库。</p>
            </div>
          )}
        </PresenceReveal>
      </Notice>
    </section>
  );
}
