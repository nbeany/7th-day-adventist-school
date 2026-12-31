import { createContext, useState, useContext, type ReactNode } from 'react';
import { jwtDecode } from 'jwt-decode';
import { useNavigate } from 'react-router-dom';

interface User {
  user_id: number;
  username: string;
  role: string;
  first_name?: string;
  must_change_password?: boolean;
}

interface AuthContextType {
  user: User | null;
  login: (access: string, refresh: string) => void;
  logout: () => void;
  isAuthenticated: boolean;
  replaceTokens: (access: string, refresh: string) => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

/** The signed-in person, as described by their token. */
function readToken(token: string): User {
  const claims = jwtDecode<User>(token);
  // Compared with ids from the API, which are numbers.
  return { ...claims, user_id: Number(claims.user_id) };
}

// Read before the first render: starting signed-out and correcting it in an
// effect sent every page refresh through /login and back to the dashboard.
function storedUser(): User | null {
  const token = localStorage.getItem('access_token');
  if (!token) return null;
  try {
    return readToken(token);
  } catch {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    return null;
  }
}

export const AuthProvider = ({ children }: { children: ReactNode }) => {
  const [user, setUser] = useState<User | null>(storedUser);
  const navigate = useNavigate();

  const login = (access: string, refresh: string) => {
    replaceTokens(access, refresh);
    navigate('/dashboard');
  };

  const logout = () => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    setUser(null);
    navigate('/login');
  };

  // Changing the password issues new tokens, whose claims no longer ask for
  // a change; the old ones would ask again after every page refresh.
  const replaceTokens = (access: string, refresh: string) => {
    localStorage.setItem('access_token', access);
    localStorage.setItem('refresh_token', refresh);
    setUser(readToken(access));
  };

  return (
    <AuthContext.Provider value={{ user, login, logout, isAuthenticated: !!user, replaceTokens }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
