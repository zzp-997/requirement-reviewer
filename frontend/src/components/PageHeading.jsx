import InkLandscape from './InkLandscape.jsx';

export default function PageHeading({ number, english, title, description, children }) {
  return (
    <header className="page-heading">
      <div className="page-title-block">
        <p className="page-eyebrow">
          <span>{number}</span>
          {english}
        </p>
        <div className="page-title-row">
          <h1>{title}</h1>
          {children && <div className="page-heading-actions">{children}</div>}
        </div>
        <p className="page-description">{description}</p>
      </div>
      <InkLandscape />
    </header>
  );
}
