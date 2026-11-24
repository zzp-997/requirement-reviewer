import InkLandscape from './InkLandscape.jsx';

export default function PageHeading({ kicker, meta, title, description, children }) {
  return (
    <header className="page-heading">
      <div className="page-title-block">
        {kicker && (
          <p className="page-kicker">
            <span>{kicker}</span>
            {meta && <span className="text-muted/80">· {meta}</span>}
          </p>
        )}
        <div className="page-title-row">
          <div>
            <h1>{title}</h1>
            {description && <p className="page-description">{description}</p>}
          </div>
          {children && <div className="page-heading-actions">{children}</div>}
        </div>
      </div>
      <InkLandscape />
    </header>
  );
}
