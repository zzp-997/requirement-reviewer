import { useId } from 'react';
import { Badge, Citations } from '../../components/ui.jsx';

const findingLabels = {
  conflict: '与规范冲突',
  missing_condition: '缺少必要条件',
  boundary_risk: '边界风险',
  needs_confirmation: '待确认事项',
};

const citationKey = (entry) =>
  JSON.stringify([
    entry.id,
    entry.datasetId,
    entry.chunkId,
    entry.metadata?.source,
    entry.metadata?.versionId,
    entry.metadata?.versionNumber,
    entry.metadata?.startLine,
    entry.metadata?.endLine,
  ]);

const uniqueCitations = (entries) => [
  ...new Map(entries.map((entry) => [citationKey(entry), entry])).values(),
];

export default function ReviewUnitResult({ unit, openSource }) {
  const headingId = useId();
  const referenceOnly = unit.status === 'undetermined';
  const hasIssues = unit.status === 'issues';
  const citedInFindings = new Set(
    unit.findings.flatMap((finding) => finding.citations.map(citationKey)),
  );
  const additionalCitations = uniqueCitations(unit.citations).filter(
    (entry) => !citedInFindings.has(citationKey(entry)),
  );
  const hasAnyCitations = unit.citations.length > 0 || citedInFindings.size > 0;

  return (
    <article
      aria-labelledby={headingId}
      className={`review-unit px-5 sm:px-6 ${hasIssues ? 'review-unit-issues' : ''}`}
    >
      <header className="flex flex-wrap items-baseline justify-between gap-3 border-b border-line/80 pb-4">
        <div className="flex flex-wrap items-baseline gap-3">
          <h3 id={headingId} className="text-[18px] font-bold text-ink">
            需求单元 {unit.unit.unitId}
          </h3>
          <span className="font-mono text-xs text-muted">
            原文第{' '}
            {unit.unit.startLine === unit.unit.endLine
              ? unit.unit.startLine
              : `${unit.unit.startLine}–${unit.unit.endLine}`}{' '}
            行
          </span>
        </div>
        <Badge tone={hasIssues ? 'danger' : referenceOnly ? 'warning' : 'success'}>
          {hasIssues ? '发现问题' : referenceOnly ? '无法判定' : '证据支持'}
        </Badge>
      </header>

      <div className="mt-5 grid gap-7 lg:grid-cols-[minmax(250px,0.82fr)_minmax(0,1.35fr)] lg:items-start">
        <section
          aria-label="需求原文"
          className="border-l-2 border-ink/45 bg-surface/80 p-4 lg:sticky lg:top-24"
        >
          <h4 className="mb-2 font-mono text-xs font-medium tracking-[0.06em] text-muted">
            需求原文
          </h4>
          <blockquote className="text-[15px] leading-[1.85] whitespace-pre-wrap text-body wrap-anywhere">
            {unit.unit.text}
          </blockquote>
        </section>

        <div className="min-w-0 space-y-6">
          <section aria-label="评审结论">
            <h4 className="mb-2 text-sm font-bold text-ink">评审结论</h4>
            <p className="text-[15.5px] leading-[1.88] whitespace-pre-wrap text-body wrap-anywhere">
              {unit.explanation}
            </p>
            {referenceOnly && hasAnyCitations && (
              <p className="mt-2 text-xs leading-6 text-muted">
                注：下列规范仅供背景核对，尚不足以直接认定该需求符合或违反规范。
              </p>
            )}
          </section>

          {unit.findings.length > 0 && (
            <section aria-label="问题与修改建议" className="border-t border-line/75 pt-5">
              <h4 className="mb-4 text-sm font-bold text-ink">问题与修改建议</h4>
              <div className="divide-y divide-line/75">
                {unit.findings.map((finding, index) => (
                  <section
                    key={index}
                    aria-label={`问题 ${index + 1}`}
                    className="py-4 first:pt-0 last:pb-0"
                  >
                    <h5 className="mb-3 flex items-center gap-2 text-[15px] font-bold text-ink">
                      <span className="font-mono text-xs text-cinnabar">
                        {String(index + 1).padStart(2, '0')}
                      </span>
                      <span>{findingLabels[finding.type] || '待核对问题'}</span>
                    </h5>
                    <dl className="grid gap-4 text-sm leading-7 sm:grid-cols-2">
                      <div className="border-l-2 border-line pl-3.5">
                        <dt className="text-xs font-bold tracking-[0.04em] text-secondary">
                          问题说明
                        </dt>
                        <dd className="mt-1 whitespace-pre-wrap text-body wrap-anywhere">
                          {finding.explanation}
                        </dd>
                      </div>
                      <div className="border-l-2 border-ink/45 pl-3.5">
                        <dt className="text-xs font-bold tracking-[0.04em] text-ink">修改建议</dt>
                        <dd className="mt-1 whitespace-pre-wrap text-body wrap-anywhere">
                          {finding.suggestion}
                        </dd>
                      </div>
                    </dl>
                    {finding.citations.length > 0 && (
                      <div className="mt-3.5 pt-2" role="group" aria-label="本项引用规范">
                        <p className="mb-1.5 font-mono text-xs text-muted">
                          {referenceOnly ? '本项参考规范' : '本项引用规范'} · 点击查看原文
                        </p>
                        <Citations
                          entries={uniqueCitations(finding.citations)}
                          openSource={openSource}
                        />
                      </div>
                    )}
                  </section>
                ))}
              </div>
            </section>
          )}

          {(additionalCitations.length > 0 || !hasAnyCitations) && (
            <section aria-label="规范依据" className="border-t border-line/75 pt-4">
              <h4 className="mb-2 text-sm font-bold text-ink">
                {citedInFindings.size ? '补充参考规范' : referenceOnly ? '参考规范' : '规范依据'}
              </h4>
              {additionalCitations.length ? (
                <>
                  <p className="mb-2 font-mono text-xs text-muted">
                    点击引用查看对应版本的规范原文
                  </p>
                  <Citations entries={additionalCitations} openSource={openSource} />
                </>
              ) : (
                <p className="text-sm text-muted">当前没有可支持判断的规范依据。</p>
              )}
            </section>
          )}
        </div>
      </div>
    </article>
  );
}
