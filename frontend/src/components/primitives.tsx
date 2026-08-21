import type { ReactNode } from 'react';
import { ConfidenceTick } from './ConfidenceTick';

export function Panel({ title, children, right }: { title: string; children: ReactNode; right?: ReactNode }) {
  return (
    <div
      style={{
        background: 'var(--bg-panel)',
        border: '1px solid var(--line-hairline)',
        borderRadius: 'var(--radius-md)',
        padding: 16,
        marginBottom: 12,
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
        <h3 style={{ fontSize: 13, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
          {title}
        </h3>
        {right}
      </div>
      {children}
    </div>
  );
}

export function EmptyState({ message }: { message: string }) {
  return (
    <div
      style={{
        color: 'var(--text-faint)',
        fontSize: 13,
        padding: '24px 0',
        textAlign: 'center',
      }}
    >
      {message}
    </div>
  );
}

export function Metric({ label, value, unit, confidence }: { label: string; value: string; unit?: string; confidence?: number }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '6px 0', borderBottom: '1px solid var(--line-hairline)' }}>
      <span style={{ color: 'var(--text-muted)', fontSize: 13 }}>{label}</span>
      <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <span className="mono" style={{ fontSize: 13 }}>
          {value}
          {unit && <span style={{ color: 'var(--text-faint)' }}> {unit}</span>}
        </span>
        {confidence !== undefined && <ConfidenceTick value={confidence} />}
      </span>
    </div>
  );
}
