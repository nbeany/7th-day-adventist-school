import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import api from '../api/axios';

interface Branding {
  name: string;
  logo: string;
}

interface BrandingContextType extends Branding {
  refreshBranding: () => Promise<void>;
}

const DEFAULTS: Branding = { name: 'School Portal', logo: '/logo.png' };

const BrandingContext = createContext<BrandingContextType>({ ...DEFAULTS, refreshBranding: async () => {} });

/** "#0d9488" -> the "175 84% 32%" form the theme's CSS variables use. */
export function hexToHsl(hex: string): { hsl: string; isLight: boolean } {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const delta = max - min;
  const lightness = (max + min) / 2;
  let hue = 0;
  if (delta) {
    if (max === r) hue = ((g - b) / delta) % 6;
    else if (max === g) hue = (b - r) / delta + 2;
    else hue = (r - g) / delta + 4;
  }
  const saturation = delta ? delta / (1 - Math.abs(2 * lightness - 1)) : 0;
  return {
    hsl: `${Math.round((hue * 60 + 360) % 360)} ${Math.round(saturation * 100)}% ${Math.round(lightness * 100)}%`,
    // Perceived brightness decides whether text on it is black or white.
    isLight: 0.299 * r + 0.587 * g + 0.114 * b > 0.6,
  };
}

function applyColor(hex: string | null, variables: string[]) {
  const root = document.documentElement.style;
  for (const name of variables) {
    if (hex) {
      const { hsl, isLight } = hexToHsl(hex);
      root.setProperty(`--${name}`, hsl);
      root.setProperty(`--${name}-foreground`, isLight ? '0 0% 10%' : '0 0% 100%');
    } else {
      // Back to the built-in theme from index.css.
      root.removeProperty(`--${name}`);
      root.removeProperty(`--${name}-foreground`);
    }
  }
}

export const BrandingProvider = ({ children }: { children: ReactNode }) => {
  const [branding, setBranding] = useState<Branding>(DEFAULTS);

  const refreshBranding = useCallback(async () => {
    try {
      const { data } = await api.get('/branding/');
      setBranding({ name: data.name, logo: data.logo || DEFAULTS.logo });
      document.title = data.name;
      applyColor(data.primary_color, ['primary', 'sidebar-primary']);
      applyColor(data.secondary_color, ['secondary', 'accent', 'sidebar-accent']);
    } catch (error) {
      console.error('Failed to load school branding', error);
    }
  }, []);

  useEffect(() => {
    refreshBranding();
  }, [refreshBranding]);

  return <BrandingContext.Provider value={{ ...branding, refreshBranding }}>{children}</BrandingContext.Provider>;
};

export const useBranding = () => useContext(BrandingContext);
