// Navigation only. Explicit action buttons execute with fresh server plans and budgets.
export const reviewStage = (record) =>
  record?.assessment?.status === 'completed'
    ? 3
    : record?.run?.status === 'completed'
      ? 2
      : record
        ? 1
        : 0;

export function reviewAction({ step, record, matches, recoveryNeeded, humanSaved, hasVerdict }) {
  if (step === 0)
    return matches
      ? { id: 'continue', target: 1, label: '查看需求单元', hint: '' }
      : { id: 'preview', label: '检查需求', hint: '' };
  if (!matches) return { id: 'edit', label: '修改需求', hint: '需求已更新，请重新检查' };
  if (recoveryNeeded)
    return { id: 'replay', label: '查看处理进度', hint: '连接中断，先查看已保存的进度' };
  if (step === 1) {
    if (reviewStage(record) >= 2)
      return {
        id: 'continue',
        target: 2,
        label: '查看规范证据',
        hint: '',
      };
    if (record?.run) return { id: 'replay', label: '查看处理进度', hint: '规范查找尚未完成' };
    return {
      id: 'retrieve',
      label: '查找规范',
      hint: '为' + record.plan.units.length + '个需求单元查找适用规范',
    };
  }
  if (step === 2) {
    if (record?.assessment?.status === 'completed')
      return {
        id: 'continue',
        target: 3,
        label: '查看评审结论',
        hint: '',
      };
    if (record?.assessment || record?.run?.status !== 'completed')
      return { id: 'replay', label: '查看处理进度', hint: '评审尚未完成' };
    if (record?.assessmentPlan?.maxGenerationRequests === 0)
      return {
        id: 'generate',
        label: '完成评审',
        hint: '暂无可用依据，将保存为无法判定',
      };
    return {
      id: 'generate',
      label: '生成评审',
      hint: '依据当前规范分析需求',
    };
  }
  return humanSaved || !hasVerdict
    ? {
        id: 'new',
        label: '新建评审',
        hint: humanSaved ? '核对意见已保存' : '评审已保存，人工核对可选',
      }
    : { id: 'save', label: '保存核对意见', hint: '' };
}
