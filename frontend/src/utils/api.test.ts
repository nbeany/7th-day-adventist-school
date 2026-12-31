import { describe, it, expect } from 'vitest';
import { defaultTermId, errorMessage } from './api';
import { hexToHsl } from '../context/BrandingContext';

describe('errorMessage', () => {
  const failed = (data: unknown) => ({ response: { data } });

  it('finds the message in every shape the API uses', () => {
    expect(errorMessage(failed({ error: 'Locked.' }), 'x')).toBe('Locked.');
    expect(errorMessage(failed({ detail: 'Not allowed.' }), 'x')).toBe('Not allowed.');
    expect(errorMessage(failed({ amount: ['Too much.'], due: ['Required.'] }), 'x')).toBe('Too much. Required.');
    expect(errorMessage(failed({ records: [{}, { status: ['Bad status.'] }] }), 'x')).toBe('Bad status.');
  });

  it('falls back when the server sent nothing usable', () => {
    expect(errorMessage(new Error('Network Error'), 'Could not save.')).toBe('Could not save.');
    expect(errorMessage(failed('<html>500</html>'), 'Could not save.')).toBe('Could not save.');
  });
});

describe('defaultTermId', () => {
  it('prefers the active term over the newest', () => {
    expect(defaultTermId([{ id: 2, is_active: false }, { id: 1, is_active: true }])).toBe('1');
    expect(defaultTermId([{ id: 2, is_active: false }])).toBe('2');
    expect(defaultTermId([])).toBe('');
  });
});

describe('hexToHsl', () => {
  it('converts colours for the theme variables', () => {
    expect(hexToHsl('#ff0000')).toEqual({ hsl: '0 100% 50%', isLight: false });
    expect(hexToHsl('#ffffff')).toEqual({ hsl: '0 0% 100%', isLight: true });
    expect(hexToHsl('#0d9488').hsl).toBe('175 84% 32%');
  });
});
