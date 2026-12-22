import { useEffect, useState } from "react";

export type Theme = "light" | "dark";

const KEY = "theme";

/** El tema elegido. Se recuerda en la ventana; la primera vez es el claro. */
export function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(() =>
    localStorage.getItem(KEY) === "dark" ? "dark" : "light",
  );
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem(KEY, theme);
  }, [theme]);
  return [theme, () => setTheme((now) => (now === "dark" ? "light" : "dark"))];
}
