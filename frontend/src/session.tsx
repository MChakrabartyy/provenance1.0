import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { get, type Me } from "./api";

interface Session {
  /** undefined until known, null when nobody is logged in */
  me: Me | null | undefined;
  /** Whether this copy of Unsum has a database, so accounts work. */
  accounts: boolean;
  check: () => Promise<void>;
}

const Context = createContext<Session>({ me: undefined, accounts: true, check: async () => {} });

export function SessionProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [accounts, setAccounts] = useState(true);

  const check = useCallback(async () => {
    const health = await get<{ accounts: boolean; session: boolean }>("/health").catch(() => ({
      accounts: false,
      session: false,
    }));
    setAccounts(health.accounts);
    setMe(health.session ? await get<Me>("/auth/me").catch(() => null) : null);
  }, []);

  useEffect(() => void check(), [check]);

  return <Context value={{ me, accounts, check }}>{children}</Context>;
}

export const useSession = () => useContext(Context);
