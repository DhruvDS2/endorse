import { createContext, useContext } from "react";
import type { CaseRow, Mode } from "./api";

export interface Origin {
  id: string;
  scroll: number;
  suffix: string;
}

export interface Shell {
  mode: Mode;
  run: string;
  query: string;
  suffix: string;
  cases: { data: CaseRow[] | null; error: string; loading: boolean; reload: () => void };
  origin: Origin | null;
  held: boolean;
  setOrigin: (origin: Origin | null) => void;
}

export const ShellContext = createContext<Shell>(null as unknown as Shell);
export const useShell = () => useContext(ShellContext);
