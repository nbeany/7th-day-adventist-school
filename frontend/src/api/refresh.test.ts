import { describe, it, expect, vi, beforeEach } from 'vitest';
import axios, { AxiosError } from 'axios';
import api from './axios';

const unauthorized = (config: any) =>
  new AxiosError('401', '401', config, null, { status: 401, data: {}, statusText: '', headers: {}, config });

describe('expired sessions', () => {
  beforeEach(() => {
    localStorage.setItem('access_token', 'old');
    localStorage.setItem('refresh_token', 'r1');
    vi.restoreAllMocks();
    api.defaults.adapter = async (config: any) => {
      if (config.headers.Authorization !== 'Bearer new') throw unauthorized(config);
      return { status: 200, data: { ok: true }, statusText: '', headers: {}, config };
    };
  });

  it('several requests expiring together share one refresh', async () => {
    const post = vi.spyOn(axios, 'post').mockResolvedValue({ data: { access: 'new', refresh: 'r2' } });
    const responses = await Promise.all([api.get('/a/'), api.get('/b/'), api.get('/c/')]);
    expect(responses.map((r) => r.data.ok)).toEqual([true, true, true]);
    expect(post).toHaveBeenCalledTimes(1);
    expect(localStorage.getItem('refresh_token')).toBe('r2');
  });

  it('uses the tokens another tab just stored', async () => {
    vi.spyOn(axios, 'post').mockImplementation(async () => {
      localStorage.setItem('access_token', 'new');
      localStorage.setItem('refresh_token', 'r2');
      throw unauthorized({});
    });
    expect((await api.get('/a/')).data.ok).toBe(true);
  });

  it('a dropped connection does not sign anyone out', async () => {
    vi.spyOn(axios, 'post').mockRejectedValue(new AxiosError('Network Error'));
    await expect(api.get('/a/')).rejects.toThrow('Network Error');
    expect(localStorage.getItem('refresh_token')).toBe('r1');
  });
});
