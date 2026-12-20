import { createContext, useContext } from "react";
import type { CaseRow, Mode } from "./api";

export interface Shell {
  mode: Mode;
  run: string;
  query: string;
  suffix: string;
  cases: { data: CaseRow[] | null; error: string; loading: boolean; reload: () => void };
}

export const ShellContext = createContext<Shell>(null as unknown as Shell);
export const useShell = () => useContext(ShellContext);
