import api from '../api/axios';

/** The most useful message in a failed API response. */
export function errorMessage(error: any, fallback: string): string {
  const data = error?.response?.data;
  if (!data || typeof data !== 'object') return fallback;
  if (typeof data.error === 'string') return data.error;
  if (typeof data.detail === 'string') return data.detail;
  const messages = textsIn(data);
  return messages.length > 0 ? messages.join(' ') : fallback;
}

/** Every string in a nested error, e.g. { guardians: [{ error: ['…'] }] }. */
function textsIn(value: unknown): string[] {
  if (typeof value === 'string') return [value];
  return value && typeof value === 'object' ? Object.values(value).flatMap(textsIn) : [];
}

/** Fetches a file from the API and saves it. Errors arrive as a Blob too,
 *  so they are unpacked into the usual shape before being rethrown. */
export async function downloadFile(url: string, filename: string): Promise<void> {
  let blob: Blob;
  try {
    blob = (await api.get(url, { responseType: 'blob' })).data;
  } catch (error: any) {
    if (error.response?.data instanceof Blob) {
      try {
        error.response.data = JSON.parse(await error.response.data.text());
      } catch {
        error.response.data = null;
      }
    }
    throw error;
  }
  const objectUrl = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(objectUrl);
}

/** The term a page should open on: the active one, not just the newest. */
export function defaultTermId(terms: { id: number; is_active: boolean }[]): string {
  return (terms.find((t) => t.is_active) ?? terms[0])?.id.toString() ?? '';
}

export const fullName = (person: { first_name: string; last_name: string }) =>
  `${person.first_name} ${person.last_name}`.trim();

export const money = (value: string | number) =>
  `ETB ${Number(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
