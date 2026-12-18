import {describe, expect, it} from 'vitest';
import {renderToStaticMarkup} from 'react-dom/server';
import {ComponentDetails, SourceDetails} from './QualityDetails';

describe('quality presentation', () => {
  it('labels model estimates and distinguishes quality flags', () => {
    const html = renderToStaticMarkup(<SourceDetails source={{
      provenance: 'model_estimate', provider: 'Open-Meteo Forecast API',
      quality: ['stale', 'partial'], pollution: {status: 'not_requested'}
    }}/>);
    expect(html).toContain('not sensor observations');
    expect(html).toContain('stale, partial');
    expect(html).toContain('no live pollution value');
  });

  it('shows fallback reasons and synthetic component sources', () => {
    const html = renderToStaticMarkup(<SourceDetails source={{
      provenance: 'synthetic_fallback', quality: ['provider_unavailable', 'fallback'],
      fallback_reason: 'Provider unavailable', attempted_provider: 'Open-Meteo'
    }}/>);
    expect(html).toContain('Synthetic fallback');
    expect(html).toContain('Provider unavailable');
    expect(html).toContain('Open-Meteo');
    expect(renderToStaticMarkup(<ComponentDetails name="pollution" metadata={{
      provenance: 'synthetic', quality: ['scenario_value']
    }}/>)).toContain('scenario pollution');
    expect(renderToStaticMarkup(<ComponentDetails name="moisture" metadata={{
      provenance: 'synthetic', quality: ['fallback'], fallback_reason: 'stale_timestamp'
    }}/>)).toContain('stale timestamp');
  });

  it('does not invent missing metadata or dates', () => {
    const html = renderToStaticMarkup(<SourceDetails source={{observed_at: 'bad'}}/>);
    expect(html).toContain('Source provenance unknown');
    expect(html).toContain('Invalid timestamp');
    expect(html).toContain('Quality not provided');
    expect(renderToStaticMarkup(<ComponentDetails name="moisture"/>)).toContain('Provenance not provided');
  });
});
