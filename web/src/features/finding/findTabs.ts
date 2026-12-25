export type Tab = "find" | "replace";

const TAB_KEYS: Record<string, Tab> = { b: "find", f: "find", l: "replace", h: "replace" };

/** La pestaña que abre Ctrl con esa tecla: las del Excel en español y las del inglés. */
export const tabOf = (key: string): Tab | undefined => TAB_KEYS[key.toLowerCase()];
