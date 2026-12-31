import { useEffect, useState } from 'react';
import api from '../api/axios';

/** The students a signed-in student or guardian may see (the API returns
 *  only those), with the first one selected. */
export function useFamilyStudents() {
  const [students, setStudents] = useState<any[]>([]);
  const [selected, setSelected] = useState('');

  useEffect(() => {
    api.get('/students/')
      .then((res) => {
        setStudents(res.data);
        if (res.data.length > 0) setSelected(res.data[0].id.toString());
      })
      .catch((error) => console.error('Failed to load students', error));
  }, []);

  return { students, selected, setSelected };
}
