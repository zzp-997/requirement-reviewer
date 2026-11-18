import { useEffect, useState } from 'react';
import { useWorkbench } from '../lib/context.js';
import { Button, Icon, Modal } from './ui.jsx';
import AnimatedTabs from './AnimatedTabs.jsx';
import { ContentTransition } from '../lib/motion.jsx';

const steps = [
  {
    title: '上传与检查',
    icon: 'upload',
    heading: '先准备一份可信的业务规范',
    description: '规范是回答和评审的依据。先确认内容，再发布到知识库。',
    actions: [
      '选择 UTF-8 编码的 Markdown 或 TXT 文件。',
      '核对原文、来源行号和分块预览；必要时调整分块。',
      '新规范选择“新建”；替换已有规范时，明确选择更新目标。',
    ],
    outcome: '能看到正确的原文与分块预览。预览完成还不代表已入库。',
    cta: '去上传并检查',
    route: 'knowledge',
    intent: 'upload-preserve',
  },
  {
    title: '发布生效',
    icon: 'library',
    heading: '确认发布，让规范成为当前依据',
    description: '检查文档内容和更新目标后发布。',
    actions: [
      '检查待发布内容和更新目标。',
      '点击“发布规范”；更新已有规范时确认版本切换。',
      '在规范目录检查“当前 / 生效”状态；更新后旧版本仍保留。',
    ],
    outcome: '规范目录显示新版本已生效，可以被后续问题和需求检索。',
    cta: '继续检查与发布',
    route: 'knowledge',
    intent: 'upload-preserve',
  },
  {
    title: '提问或评审',
    icon: 'chat',
    heading: '选择你这次要完成的任务',
    description: '查一个明确问题用知识问答，检查一段需求用需求评审。',
    actions: [
      '知识问答：输入具体业务问题，选择仅检索或检索并回答。',
      '需求评审：填写需求，检查单元后点击“查找规范”。',
      '查看规范后点击“生成评审”，结果自动保存。',
    ],
    outcome: '得到带原文依据的回答，或逐单元展示的问题、待确认项和建议。',
    cta: '去知识问答',
    route: 'qa',
  },
  {
    title: '核对与回看',
    icon: 'review',
    heading: '结论需要回到原文中核对',
    description: '引用能追溯来源，人工核对决定这份结果是否可采用。',
    actions: [
      '点击引用，核对规范版本、原文行号与结论是否一致。',
      '支持人工核对的结果，选择正确或需改进并保存备注。',
      '通过历史记录回看、导出；规范未覆盖时先补充依据。',
    ],
    outcome: '历史记录可随时查看，人工核对按需填写。',
    cta: '去核对评审记录',
    route: 'reviews',
  },
];

export default function WorkflowGuide({ open, onOpenChange, initialStep = 0 }) {
  const { task, status, navigate } = useWorkbench();
  const [step, setStep] = useState(initialStep),
    [branch, setBranch] = useState('qa');
  useEffect(() => {
    if (open) setStep(initialStep);
  }, [open, initialStep]);
  const current = steps[step];
  const go = () => {
    onOpenChange(false);
    navigate(step === 2 ? branch : current.route, current.intent);
  };
  return (
    <Modal
      open={open}
      onOpenChange={onOpenChange}
      title="操作指南"
      description="准备规范 → 发布生效 → 提问或评审 → 核对与回看"
      className="workflow-modal"
    >
      <div className="grid md:grid-cols-[210px_minmax(0,1fr)]">
        <nav
          className="grid grid-cols-2 gap-2 border-b border-line bg-paper p-4 md:grid-cols-1 md:content-start md:border-b-0 md:border-r md:p-5"
          aria-label="操作流程步骤"
        >
          {steps.map((item, index) => (
            <button
              type="button"
              key={item.title}
              aria-current={step === index ? 'step' : undefined}
              onClick={() => setStep(index)}
              className={`flex min-h-14 items-center gap-3 rounded-paper border px-3 py-3 text-left text-xs transition-colors duration-150 ${step === index ? 'border-ink/50 bg-mist/50 text-ink' : 'border-transparent text-muted hover:bg-mist'}`}
            >
              <span
                className={`grid size-7 shrink-0 place-items-center rounded-full font-mono text-xs tabular-nums ${step === index ? 'bg-ink text-paper' : 'border border-line'}`}
              >
                {String(index + 1).padStart(2, '0')}
              </span>
              <span className="font-semibold">{item.title}</span>
            </button>
          ))}
          <p className="col-span-2 mt-3 border-t border-line pt-4 text-xs leading-6 text-muted md:col-span-1">
            当前知识库
            <br />
            <strong className="font-semibold text-ink">
              {status.data?.ready ? `${status.data.documentCount}份生效规范` : '尚未就绪'}
            </strong>
          </p>
        </nav>
        <div className="min-w-0 p-5 sm:p-7">
          <ContentTransition value={step}>
            <span className="mb-5 inline-flex size-11 items-center justify-center rounded-paper border border-line bg-paper text-ink">
              <Icon name={current.icon} className="guide-icon" />
            </span>
            <h3 className="mb-3 text-lg font-semibold">{current.heading}</h3>
            <p className="mb-5 text-sm leading-7 text-muted">{current.description}</p>
            <ol className="space-y-3 text-sm leading-7 text-body">
              {current.actions.map((action, index) => (
                <li key={action} className="flex gap-3">
                  <span className="shrink-0 font-mono text-xs leading-7 text-muted">
                    {index + 1}.
                  </span>
                  <span>{action}</span>
                </li>
              ))}
            </ol>
            <div className="mt-6 border-l-2 border-line bg-paper px-4 py-3">
              <p className="mb-1 text-xs font-semibold text-ink">完成标志</p>
              <p className="text-sm leading-7 text-muted">{current.outcome}</p>
            </div>
            {step === 2 && (
              <div className="mt-5">
                <AnimatedTabs
                  label="引导任务选择"
                  variant="segment"
                  value={branch}
                  onChange={setBranch}
                  items={[
                    { id: 'qa', label: '知识问答' },
                    { id: 'reviews', label: '需求评审' },
                  ]}
                />
              </div>
            )}
            <Button variant="primary" className="mt-6" onClick={go} disabled={!!task.busy}>
              {step === 2 ? `去${branch === 'qa' ? '知识问答' : '需求评审'}` : current.cta}
              <Icon name="arrow" />
            </Button>
          </ContentTransition>
        </div>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-4 sm:px-7">
        <div className="flex gap-2">
          <Button onClick={() => setStep(step - 1)} disabled={step === 0}>
            上一步
          </Button>
          {step < steps.length - 1 ? (
            <Button onClick={() => setStep(step + 1)}>下一步</Button>
          ) : (
            <Button onClick={() => onOpenChange(false)}>关闭指南</Button>
          )}
        </div>
      </div>
    </Modal>
  );
}
