const envApiBase = (process.env.REACT_APP_API_URL || '').trim().replace(/\/$/, '');

const defaultApiBase =
  typeof window !== 'undefined' &&
  (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1')
    ? 'http://localhost:8001/api'
    : typeof window !== 'undefined'
      ? `${window.location.origin}/api`
      : '/api';

export const API_URL = envApiBase || defaultApiBase;

type JsonValue = Record<string, unknown> | unknown[] | string | number | boolean | null;

const safeParseJson = async (response: Response): Promise<JsonValue | null> => {
  try {
    return await response.json();
  } catch {
    return null;
  }
};

export const fetchJson = async <T = any>(url: string, init?: RequestInit): Promise<T> => {
  const response = await fetch(url, init);
  const data = await safeParseJson(response);

  if (!response.ok) {
    const detail =
      data && typeof data === 'object' && !Array.isArray(data)
        ? (data as Record<string, unknown>).detail
        : null;
    const message = typeof detail === 'string' ? detail : `HTTP ${response.status}`;
    throw new Error(message);
  }

  if (data === null) {
    throw new Error('Некорректный JSON в ответе сервера');
  }

  return data as T;
};
