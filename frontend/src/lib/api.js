export class ApiError extends Error {
  constructor(message, detail = {}, status = 0) {
    super(message);
    this.detail = detail;
    this.status = status;
  }
}

const reads = new Map();
const aborted = () => new DOMException('读取已取消。', 'AbortError');

// Only in-flight GETs are shared. Every subscriber owns its cancellation;
// the transport ends when the last subscriber leaves. Results are never cached.
function read(path, signal) {
  if (signal?.aborted) return Promise.reject(aborted());
  let entry = reads.get(path);
  if (!entry) {
    const controller = new AbortController();
    entry = { controller, subscribers: 0 };
    reads.set(path, entry);
    entry.promise = send(path, { signal: controller.signal }).finally(() => {
      if (reads.get(path) === entry) reads.delete(path);
    });
  }
  entry.subscribers++;
  return new Promise((resolve, reject) => {
    let settled = false;
    const finish = (callback, value) => {
      if (settled) return;
      settled = true;
      signal?.removeEventListener('abort', cancel);
      entry.subscribers--;
      callback(value);
    };
    const cancel = () => {
      finish(reject, aborted());
      if (!entry.subscribers) {
        if (reads.get(path) === entry) reads.delete(path);
        entry.controller.abort();
      }
    };
    signal?.addEventListener('abort', cancel, { once: true });
    entry.promise.then(
      (value) => finish(resolve, value),
      (error) => finish(reject, error),
    );
  });
}

// One attempt only, including uploads and model executions.
export function request(path, options = {}) {
  if (!path.startsWith('/api/rag/') || path.includes('#'))
    return Promise.reject(new Error('API路径无效。'));
  if (options.payload !== undefined && options.form !== undefined)
    return Promise.reject(new Error('不能同时发送JSON和上传表单。'));
  return options.payload === undefined && options.form === undefined
    ? read(path, options.signal)
    : send(path, options);
}

async function send(path, { payload, form, signal } = {}) {
  const mutation = payload !== undefined || form !== undefined;
  const body = payload !== undefined ? JSON.stringify(payload) : form;
  let response;
  try {
    response = await fetch(path, {
      signal,
      cache: 'no-store',
      ...(payload !== undefined
        ? {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body,
          }
        : {}),
      ...(form !== undefined ? { method: 'POST', body } : {}),
    });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new ApiError(
      mutation ? '连接中断，请查看已保存的处理进度。' : '暂时无法读取，请检查连接后刷新。',
    );
  }
  let data;
  try {
    data = await response.json();
  } catch {
    throw new ApiError('服务响应异常，请稍后查看处理结果。', {}, response.status);
  }
  if (!response.ok)
    throw new ApiError(
      data.error?.message || '操作未完成，请稍后再试。',
      data.error || {},
      response.status,
    );
  return data;
}

export const fileName = (source) => (source || '').split(/[\\/]/).at(-1) || '规范文档';
export function download(data, name) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }),
  );
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export function assessmentSummary(record) {
  const assessment = record?.assessment;
  if (!assessment)
    return { tone: 'neutral', title: '等待生成评审', description: '确认本次证据范围后生成评审。' };
  if (assessment.status !== 'completed')
    return {
      tone: 'danger',
      title: assessment.status === 'processing' ? '正在评审' : '评审未完成',
      description: assessment.message || '请回看记录确认状态，不会自动重新生成。',
    };
  const units = assessment.result.units;
  const conflicts = units.flatMap((u) => u.findings).filter((f) => f.type === 'conflict').length;
  const issues = units.filter((u) => u.status === 'issues').length;
  const unknown = units.filter((u) => u.status === 'undetermined').length;
  if (conflicts)
    return {
      tone: 'danger',
      title: `发现${conflicts}项规范冲突`,
      description: '请核对冲突条款，调整需求或补充例外依据。',
    };
  if (issues)
    return {
      tone: 'warning',
      title: `${issues}个需求单元需补充或确认`,
      description: '请逐项核对问题、依据与建议。',
    };
  if (unknown || !units.length)
    return {
      tone: 'warning',
      title: '现有规范不足，无法判定',
      description: '请补充适用规范或向业务方确认，暂不认定符合或违规。',
    };
  return {
    tone: 'success',
    title: '当前证据支持这些需求',
    description: '结论仅覆盖本次选用的证据，请人工核对。',
  };
}
export const unitPriority = (unit) =>
  unit.findings?.some((f) => f.type === 'conflict')
    ? 0
    : unit.status === 'issues'
      ? 1
      : unit.status === 'undetermined'
        ? 2
        : 3;
export const reviewMatches = (record, input) =>
  !!record &&
  record.plan.originalText === input.text &&
  record.plan.retrievalMode === input.mode &&
  record.plan.topK === input.topK &&
  record.plan.candidateK === input.candidateK;
