export type ComponentMetadata = {
  provenance?: string;
  source?: string;
  quality?: string[];
  fallback_reason?: string;
  observed_at?: string | null;
};

export type SourceMetadata = ComponentMetadata & {
  provider?: string;
  status?: string;
  observation_kind?: string;
  retrieved_at?: string;
  attempted_provider?: string;
  fallback_reason?: string;
  pollution?: {status?: string; provenance?: string};
};

const readable = (value?: string) => value ? value.replaceAll('_', ' ') : 'Unknown';
const flags = (value?: string[]) => Array.isArray(value)
  ? value.length ? value.map(readable).join(', ') : 'No flags reported'
  : 'Quality not provided';

export function SourceDetails({source}: {source?: SourceMetadata}) {
  const provenance = source?.provenance;
  const label = provenance === 'model_estimate' ? 'Weather model estimates · not sensor observations'
    : provenance === 'synthetic_fallback' ? 'Synthetic fallback'
    : provenance === 'synthetic' ? 'Synthetic scenario'
    : 'Source provenance unknown';
  return <details className="quality-details" open>
    <summary>Data quality details</summary>
    <div className="source-meta">
    <span>DATA TYPE <b>{label}</b></span>
    <span>PROVIDER <b>{source?.provider || 'Not provided'}</b></span>
    <span>MODEL / SCENARIO TIME <b>{formatTime(source?.observed_at)}</b></span>
    <span>RETRIEVED <b>{formatTime(source?.retrieved_at)}</b></span>
    <span>QUALITY <b>{flags(source?.quality)}</b></span>
    {source?.attempted_provider && <span>ATTEMPTED PROVIDER <b>{source.attempted_provider}</b></span>}
    {source?.fallback_reason && <span>FALLBACK REASON <b>{readable(source.fallback_reason)}</b></span>}
    <span>POLLUTION <b>{source?.pollution?.status === 'not_requested' ? 'Not requested · no live pollution value'
      : provenance === 'synthetic' || provenance === 'synthetic_fallback' ? 'Synthetic scenario only' : 'No live pollution data reported'}</b></span>
    </div>
  </details>;
}

function formatTime(value?: string | null) {
  if (!value) return 'Not provided';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Invalid timestamp' : date.toLocaleString();
}

export function ComponentDetails({name, metadata}: {name: string; metadata?: ComponentMetadata}) {
  return <small className="component-meta">
    {metadata?.provenance === 'model_estimate' ? 'Model estimate · unvalidated humidity proxy'
      : metadata?.provenance === 'synthetic' ? 'Synthetic' : 'Provenance not provided'}
    {name === 'pollution' && metadata?.provenance === 'synthetic' && ' · scenario pollution'}
    {['vulnerability', 'degradation', 'consequence'].includes(name) && metadata?.provenance === 'synthetic' && ' · illustrative asset attribute'}
    {' · '}{flags(metadata?.quality)}
    {metadata?.source && <> · {metadata.source}</>}
    {metadata?.fallback_reason && <> · Reason: {readable(metadata.fallback_reason)}</>}
  </small>;
}
