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
    description: '规范是回答和评审的依据。先确认原文与分块，再发布到知识库。',
    actions: [
      '选择 UTF-8 编码的 Markdown 或 TXT 文件。',
      '核对原文、来源行号和分块预览；必要时调整分块参数。',
      '新规范选择“新建独立规范”；替换已有规范时，明确选择更新目标。',
    ],
    outcome: '能看到正确的原文与分块预览。预览完成尚不代表已入库。',
    cta: '去上传并检查',
    route: 'knowledge',
    intent: 'upload-preserve',
  },
  {
    title: '发布生效',
    icon: 'library',
    heading: '确认发布，让规范成为现行依据',
    description: '检查文档内容和更新目标后发布生效。',
    actions: [
      '检查待发布内容与更新目标。',
      '点击“发布规范”；更新已有规范时确认版本切换。',
      '在规范目录核对“生效中”状态；更新后历史版本仍完整保留。',
    ],
    outcome: '规范目录显示新版本已生效，可被后续问答与需求评审检索。',
    cta: '继续检查与发布',
    route: 'knowledge',
    intent: 'upload-preserve',
  },
  {
    title: '提问或评审',
    icon: 'chat',
    heading: '选择本次要开展的工作',
    description: '查单个明确问题用知识问答，对照规范审阅整段需求用需求评审。',
    actions: [
      '知识问答：输入具体业务问题，选择检索并回答或仅检索原文。',
      '需求评审：填写需求，检查单元后点击“查找规范”。',
      '核对命中的规范证据后点击“生成评审”，结果自动保存。',
    ],
    outcome: '得到附带行号引用的回答，或按需求单元归类的冲突、缺失条件与建议。',
    cta: '去知识问答',
    route: 'qa',
  },
  {
    title: '核对与回看',
    icon: 'review',
    heading: '结论须回到规范原文中核实',
    description: '引用可直达对应版本与行号，人工核对决定结果是否采纳。',
    actions: [
      '点击任意引用标签，对照规范版本、原文行号核实结论。',
      '在问答核对或评审结论页按需记录人工核对意见并落印保存。',
      '随时通过历史记录免费回看或导出；规范未覆盖时先补充依据。',
    ],
    outcome: '历史记录随时可查，人工核对结论与生成结果清晰区分。',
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
      <div className="grid md:grid-cols-[216px_minmax(0,1fr)]">
        <nav
          className="grid grid-cols-2 gap-1.5 border-b border-line bg-surface/55 p-4 md:grid-cols-1 md:content-start md:border-r md:border-b-0 md:p-5"
          aria-label="操作流程步骤"
        >
          {steps.map((item, index) => (
            <button
              type="button"
              key={item.title}
              aria-current={step === index ? 'step' : undefined}
              onClick={() => setStep(index)}
              className={`flex min-h-13 items-center gap-3 rounded-paper border-l-2 px-3 py-2.5 text-left text-xs transition-colors duration-150 ${
                step === index
                  ? 'border-l-cinnabar bg-mist/65 text-ink'
                  : 'border-l-transparent text-secondary hover:bg-mist/40 hover:text-ink'
              }`}
            >
              <span
                className={`grid size-6 shrink-0 place-items-center rounded-full font-mono text-[11px] tabular-nums ${
                  step === index ? 'bg-ink text-paper' : 'border border-line text-muted'
                }`}
              >
                {String(index + 1).padStart(2, '0')}
              </span>
              <span className="text-sm font-medium">{item.title}</span>
            </button>
          ))}
          <p className="col-span-2 mt-3 border-t border-line pt-4 text-xs leading-6 text-muted md:col-span-1">
            当前知识库
            <br />
            <strong className="font-mono font-medium text-ink">
              {status.data?.ready
                ? `${status.data.documentCount}份生效 · ${status.data.chunkCount}片段`
                : '尚未就绪'}
            </strong>
          </p>
        </nav>

        <div className="min-w-0 p-5 sm:p-7">
          <ContentTransition value={step}>
            <div className="mb-4 flex items-center gap-3">
              <span className="inline-flex size-9 items-center justify-center border border-ink/25 bg-surface text-ink">
                <Icon name={current.icon} className="guide-icon" />
              </span>
              <span className="font-mono text-xs text-cinnabar">第 0{step + 1} 步 / 共 04 步</span>
            </div>
            <h3 className="mb-2 text-[20px] font-bold text-ink">{current.heading}</h3>
            <p className="mb-5 text-sm leading-7 text-secondary">{current.description}</p>
            <ol className="space-y-2.5 border-t border-line/70 pt-4 text-sm leading-7 text-body">
              {current.actions.map((action, index) => (
                <li key={action} className="flex gap-3">
                  <span className="shrink-0 font-mono text-xs leading-7 text-muted">
                    0{index + 1}
                  </span>
                  <span>{action}</span>
                </li>
              ))}
            </ol>
            <div className="mt-5 border-l-[3px] border-ink bg-surface/80 px-4 py-3">
              <p className="mb-0.5 font-mono text-xs font-medium text-ink">完成标志</p>
              <p className="text-sm leading-6 text-secondary">{current.outcome}</p>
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

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-3.5 sm:px-7">
        <span className="font-mono text-xs text-muted">引导仅切换视图，不自动触发模型调用</span>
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
