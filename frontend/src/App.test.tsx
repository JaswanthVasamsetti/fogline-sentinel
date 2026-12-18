// @vitest-environment jsdom
import {afterEach, describe, expect, it, vi} from 'vitest';
import {cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react';
import App from './App';

function dashboard(mode: 'synthetic' | 'live') {
  const live = mode === 'live';
  return {
    region: 'Demo region', scenario: 'normal', data_mode: mode,
    generated_at: '2026-12-18T12:00:00Z',
    source: {
      provider: live ? 'Open-Meteo Forecast API' : 'Deterministic demo scenario',
      status: 'available', provenance: live ? 'model_estimate' : 'synthetic',
      quality: [], observed_at: '2026-12-18T12:00:00Z',
      values: {temperature_c: {value: live ? 14 : 27, unit: '°C'}},
      pollution: {status: live ? 'not_requested' : 'synthetic'},
    },
    assets: [{
      id: 'demo', name: 'Demo asset', district: 'Demo', type: 'Tower',
      lat: 0, lon: 0, assigned_to: null, assignment_version: 0, maintenance: [],
      risk: {score: live ? 60 : 50, category: 'High',
        factors: [{factor: 'moisture', score: live ? 60 : 38, weight: .35, contribution: 21}],
        component_metadata: {moisture: {provenance: live ? 'model_estimate' : 'synthetic', quality: ['fresh']}}},
    }],
    alerts: [], events: [], risk_model: {limitations: 'Demo only'},
  };
}

const response = (data: unknown) => ({ok: true, json: async () => data});
afterEach(() => {cleanup(); vi.unstubAllGlobals();});

describe('dashboard interactions', () => {
  it('switches modes and toggles quality details', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => response(dashboard(url.includes('mode=live') ? 'live' : 'synthetic'))));
    render(<App/>);
    expect(screen.getByText('Loading demo…')).toBeTruthy();
    await screen.findByText('Synthetic scenario');
    const details = screen.getByText('Data quality details').closest('details')!;
    fireEvent.click(screen.getByText('Data quality details'));
    expect(details.open).toBe(false);
    fireEvent.click(screen.getByText('Data quality details'));
    expect(details.open).toBe(true);
    fireEvent.change(screen.getByLabelText('DATA MODE'), {target: {value: 'live'}});
    await screen.findByText('Weather model estimates · not sensor observations');
    expect(screen.getAllByText('60.0')).toHaveLength(2);
    expect(screen.getByText('14')).toBeTruthy();
  });

  it('ignores a delayed response after switching back', async () => {
    let resolveLive!: (value: unknown) => void;
    const delayed = new Promise(resolve => {resolveLive = resolve;});
    vi.stubGlobal('fetch', vi.fn((url: string) => url.includes('mode=live') ? delayed : Promise.resolve(response(dashboard('synthetic')))));
    render(<App/>);
    await screen.findByText('Synthetic scenario');
    fireEvent.change(screen.getByLabelText('DATA MODE'), {target: {value: 'live'}});
    fireEvent.change(screen.getByLabelText('DATA MODE'), {target: {value: 'synthetic'}});
    await screen.findByText('Synthetic scenario');
    resolveLive(response(dashboard('live')));
    await waitFor(() => expect(screen.getByText('Synthetic scenario')).toBeTruthy());
    expect(screen.queryByText('Weather model estimates · not sensor observations')).toBeNull();
  });

  it('shows an API error', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => {throw Error('offline');}));
    render(<App/>);
    await screen.findByText(/offline/);
  });

  it('shows empty assets and fallback details without inventing metadata', async () => {
    const empty = dashboard('live');
    empty.assets = [];
    empty.source.provenance = 'synthetic_fallback';
    Object.assign(empty.source, {fallback_reason: 'Provider unavailable', quality: ['fallback']});
    vi.stubGlobal('fetch', vi.fn(async () => response(empty)));
    render(<App/>);
    await screen.findByText('No assets returned.');
    expect(screen.getByText('Provider unavailable')).toBeTruthy();
    expect(screen.getByText('Synthetic fallback')).toBeTruthy();
  });

  it('reuses the request ID after an unconfirmed save', async () => {
    const posts: Array<Record<string, unknown>> = [];
    vi.stubGlobal('fetch', vi.fn(async (_url: string, options?: RequestInit) => {
      if (options?.method === 'POST') {
        posts.push(JSON.parse(String(options.body)));
        if (posts.length === 1) throw Error('offline');
        return response({});
      }
      return response(dashboard('synthetic'));
    }));
    render(<App/>);
    await screen.findByText('Synthetic scenario');
    fireEvent.change(screen.getByLabelText('ASSIGN SIMULATED INSPECTION'), {target: {value: 'Coordinator'}});
    fireEvent.click(screen.getByRole('button', {name: 'Assign'}));
    await screen.findByText(/Could not confirm the save/);
    fireEvent.click(screen.getByRole('button', {name: 'Assign'}));
    await screen.findByText('Simulated assignment saved.');
    expect(posts).toHaveLength(2);
    expect(posts[0].request_id).toBeTruthy();
    expect(posts[1]).toEqual(posts[0]);
    expect(posts[0].expected_version).toBe(0);
  });

  it('refreshes after a version conflict', async () => {
    vi.stubGlobal('fetch', vi.fn(async (_url: string, options?: RequestInit) =>
      options?.method === 'POST' ? {ok: false, status: 409} : response(dashboard('synthetic'))));
    render(<App/>);
    await screen.findByText('Synthetic scenario');
    fireEvent.change(screen.getByLabelText('ASSIGN SIMULATED INSPECTION'), {target: {value: 'Coordinator'}});
    fireEvent.click(screen.getByRole('button', {name: 'Assign'}));
    await screen.findByText(/Assignment changed/);
  });
});
