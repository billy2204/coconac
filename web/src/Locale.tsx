import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { LOCALE_KEY, translate, type Locale } from "./translations";

type Language = {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (text: string) => string;
};
const Context = createContext<Language | null>(null);
export function useLocale() {
  const value = useContext(Context);
  if (!value) throw Error("Missing LocaleProvider");
  return value;
}
export function LocaleProvider({ children }: { children: ReactNode }) {
  const [locale, setLocale] = useState<Locale>(() => {
    try {
      return localStorage.getItem(LOCALE_KEY) === "en" ? "en" : "vi";
    } catch {
      return "vi";
    }
  });
  const t = (text: string) => translate(locale, text);
  useEffect(() => {
    document.documentElement.lang = locale;
    document.title = "CoCoNac · " + translate(locale, "Đo độ chín dừa");
    try {
      localStorage.setItem(LOCALE_KEY, locale);
    } catch {
      /* The selection still works for this session. */
    }
  }, [locale]);
  return <Context.Provider value={{ locale, setLocale, t }}>{children}</Context.Provider>;
}
