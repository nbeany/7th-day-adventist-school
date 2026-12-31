import api from '../api/axios';

const DIFFERENT_PERSON = 'Is this really a different person? Press OK to register them anyway.';
const REPLACE = 'Press OK to replace them.';

/** Problems the office may knowingly accept: the flag that says so, and the question to ask. */
const CONFIRMABLE: Record<string, { flag: string; question: string }> = {
  duplicate_student: { flag: 'allow_duplicate', question: DIFFERENT_PERSON },
  duplicate_teacher: { flag: 'allow_duplicate', question: DIFFERENT_PERSON },
  shared_phone: { flag: 'allow_shared_phone', question: DIFFERENT_PERSON },
  course_taken: { flag: 'replace', question: REPLACE },
  homeroom_taken: { flag: 'replace', question: REPLACE },
};

/**
 * Posts a form. When the server needs a decision first, asks and retries.
 * Returns null if the person decides not to go ahead.
 */
export async function register(url: string, payload: any): Promise<any | null> {
  try {
    return (await api.post(url, payload)).data;
  } catch (error: any) {
    const data = error.response?.data;
    const confirmable = CONFIRMABLE[data?.code];
    if (!confirmable) throw error;
    if (!window.confirm(`${data.error}\n\n${confirmable.question}`)) return null;
    const { flag } = confirmable;
    const accepted = flag === 'allow_shared_phone' && payload.guardians
      ? { ...payload, guardians: payload.guardians.map((g: any) => ({ ...g, [flag]: true })) }
      : { ...payload, [flag]: true };
    return register(url, accepted);
  }
}
