import type { InfoTabProps } from './InfoPanel';

export function OverviewTab({ info }: InfoTabProps) {
  return (
    <>
      <p>{info.overview}</p>
      {info.structure.length > 0 && (
        <>
          <h3>Key facts</h3>
          <ul>
            {info.structure.slice(0, 3).map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

function List({ title, items }: { title: string; items: string[] }) {
  return (
    <>
      <h3>{title}</h3>
      {items.length ? (
        <ul>
          {items.map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
      ) : (
        <p>Not written yet.</p>
      )}
    </>
  );
}

export const StructureTab = ({ info }: InfoTabProps) => <List title="Structure" items={info.structure} />;
export const FunctionTab = ({ info }: InfoTabProps) => <List title="Function" items={info.function} />;
export const ClinicalTab = ({ info }: InfoTabProps) => <List title="Clinical relevance" items={info.clinical} />;
