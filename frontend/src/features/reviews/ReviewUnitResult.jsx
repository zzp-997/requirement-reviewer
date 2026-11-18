import { useId } from 'react';
import { Badge, Citations } from '../../components/ui.jsx';

const findingLabels = {
  conflict: '与规范冲突',
  missing_condition: '缺少必要条件',
  boundary_risk: '边界风险',
  needs_confirmation: '待确认',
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
      className="review-unit overflow-hidden border border-line bg-surface/65"
    >
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-4 sm:px-5">
        <div>
          <h3 id={headingId} className="text-base font-bold text-ink">
            需求单元 {unit.unit.unitId}
          </h3>
          <p className="mt-1 text-xs text-muted">
            来源：需求原文第
            {unit.unit.startLine === unit.unit.endLine
              ? unit.unit.startLine
              : unit.unit.startLine + '–' + unit.unit.endLine}
            行
          </p>
        </div>
        <Badge tone={unit.status === 'issues' ? 'danger' : referenceOnly ? 'warning' : 'success'}>
          {unit.status === 'issues' ? '发现问题' : referenceOnly ? '无法判定' : '证据支持'}
        </Badge>
      </header>
      <div className="space-y-6 p-4 sm:p-5">
        <section aria-label="需求原文" className="border-l-2 border-brand bg-paper p-4">
          <h4 className="mb-2 text-sm font-bold text-ink">需求原文</h4>
          <blockquote className="whitespace-pre-wrap text-sm leading-7 text-body wrap-anywhere">
            {unit.unit.text}
          </blockquote>
        </section>
        <section aria-label="评审结论">
          <h4 className="mb-2 text-sm font-bold text-ink">评审结论</h4>
          <p className="whitespace-pre-wrap text-sm leading-7 text-body wrap-anywhere">
            {unit.explanation}
          </p>
          {referenceOnly && hasAnyCitations && (
            <p className="mt-2 text-xs leading-6 text-muted">
              引用规范仅供核对，尚不足以认定需求符合或违反规范。
            </p>
          )}
        </section>
        {unit.findings.length > 0 && (
          <section aria-label="问题与修改建议">
            <h4 className="mb-3 text-sm font-bold text-ink">问题与修改建议</h4>
            <div className="space-y-3">
              {unit.findings.map((finding, index) => (
                <section
                  key={index}
                  aria-label={'问题 ' + (index + 1)}
                  className="rounded-paper border border-line bg-paper p-4"
                >
                  <h5 className="mb-4 text-sm font-bold text-ink">
                    {unit.findings.length > 1 ? index + 1 + '. ' : ''}
                    {findingLabels[finding.type] || '待核对问题'}
                  </h5>
                  <dl className="space-y-4 text-sm leading-7">
                    <div>
                      <dt className="font-bold text-ink">问题说明</dt>
                      <dd className="mt-1 whitespace-pre-wrap text-body wrap-anywhere">
                        {finding.explanation}
                      </dd>
                    </div>
                    <div>
                      <dt className="font-bold text-ink">修改建议</dt>
                      <dd className="mt-1 whitespace-pre-wrap text-body wrap-anywhere">
                        {finding.suggestion}
                      </dd>
                    </div>
                  </dl>
                  {finding.citations.length > 0 && (
                    <div
                      className="mt-4 border-t border-line pt-4"
                      role="group"
                      aria-label="本项引用规范"
                    >
                      <p className="mb-2 text-xs font-bold text-body">
                        {referenceOnly ? '本项参考规范' : '本项引用规范'}
                        <span className="ml-2 font-medium text-muted">点击查看原文</span>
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
          <section aria-label="规范依据" className="border-t border-line pt-4">
            <h4 className="mb-2 text-sm font-bold text-ink">
              {citedInFindings.size ? '补充参考规范' : referenceOnly ? '参考规范' : '规范依据'}
            </h4>
            {additionalCitations.length ? (
              <>
                <p className="mb-2 text-xs text-muted">点击引用查看对应版本的规范原文。</p>
                <Citations entries={additionalCitations} openSource={openSource} />
              </>
            ) : (
              <p className="text-sm text-muted">当前没有可支持判断的规范依据。</p>
            )}
          </section>
        )}
      </div>
    </article>
  );
}
