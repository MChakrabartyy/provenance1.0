/** Signing up, logging in, and getting back in with a recovery code. */

import { type FormEvent, type ReactNode, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { post, useAction } from "../api";
import { useSession } from "../session";
import { Field, Loading, Once, Problem, useTitle } from "../ui";

function Gate({ children }: { children: ReactNode }) {
  const { me, accounts } = useSession();
  if (me === undefined) return <Loading what="your account" />;
  if (me) return <Navigate to="/book" replace />;
  if (!accounts) {
    return (
      <main id="main" className="page narrow">
        <h1>Accounts are not open yet</h1>
        <p>
          You can use everything on the sample portfolio in the meantime. <Link to="/sample">Open the sample</Link>
        </p>
      </main>
    );
  }
  return (
    <main id="main" className="page narrow">
      {children}
    </main>
  );
}

function KeepCode({ code }: { code: string }) {
  const { check } = useSession();
  const go = useNavigate();
  return (
    <main id="main" className="page narrow">
      <h1>Keep this recovery code</h1>
      <p>
        It is the only way back in if you forget your password, because Unsum does not send email. It is shown once, and
        it stops working after you use it.
      </p>
      <Once text={code} label="Recovery code" />
      <button type="button" className="button" onClick={() => void check().then(() => go("/book"))}>
        I have saved it
      </button>
    </main>
  );
}

export function SignUpPage() {
  useTitle("Sign up");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState<string | null>(null);
  const { busy, error, run } = useAction();
  if (code) return <KeepCode code={code} />;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      const made = await post<{ recovery_code: string }>("/auth/signup", { email, password });
      setCode(made.recovery_code);
    });
  };
  return (
    <Gate>
      <h1>Start your own</h1>
      <p>It is free. Your email is only used to log you in.</p>
      <form className="stack" onSubmit={submit}>
        <Email value={email} set={setEmail} />
        <Field
          label="Password"
          type="password"
          autoComplete="new-password"
          minLength={10}
          required
          hint="At least 10 characters"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <Problem text={error} />
        <button type="submit" className="button" disabled={busy}>
          Sign up
        </button>
      </form>
      <p>
        Already have an account? <Link to="/login">Log in</Link>
      </p>
      <p className="hint">
        <Link to="/privacy">What Unsum stores</Link>
      </p>
    </Gate>
  );
}

export function LogInPage() {
  useTitle("Log in");
  const { check } = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { busy, error, run } = useAction();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await post("/auth/login", { email, password });
      await check();
    });
  };
  return (
    <Gate>
      <h1>Log in</h1>
      <form className="stack" onSubmit={submit}>
        <Email value={email} set={setEmail} />
        <Field
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <Problem text={error} />
        <button type="submit" className="button" disabled={busy}>
          Log in
        </button>
      </form>
      <p>
        <Link to="/recover">Forgot your password?</Link>
      </p>
      <p>
        New here? <Link to="/signup">Sign up</Link>
      </p>
    </Gate>
  );
}

export function RecoverPage() {
  useTitle("Get back in");
  const [email, setEmail] = useState("");
  const [old, setOld] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState<string | null>(null);
  const { busy, error, run } = useAction();
  if (code) return <KeepCode code={code} />;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      const made = await post<{ recovery_code: string }>("/auth/recover", { email, code: old, password });
      setCode(made.recovery_code);
    });
  };
  return (
    <Gate>
      <h1>Get back in</h1>
      <p>
        Use the recovery code you were given when you signed up. Every device is logged out, and any API tokens stop
        working.
      </p>
      <form className="stack" onSubmit={submit}>
        <Email value={email} set={setEmail} />
        <Field
          label="Recovery code"
          autoComplete="off"
          required
          value={old}
          onChange={(event) => setOld(event.target.value)}
        />
        <Field
          label="New password"
          type="password"
          autoComplete="new-password"
          minLength={10}
          required
          hint="At least 10 characters"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <Problem text={error} />
        <button type="submit" className="button" disabled={busy}>
          Set new password
        </button>
      </form>
      <p>
        <Link to="/login">Back to log in</Link>
      </p>
    </Gate>
  );
}

function Email({ value, set }: { value: string; set: (value: string) => void }) {
  return (
    <Field
      label="Email"
      type="email"
      autoComplete="email"
      required
      value={value}
      onChange={(event) => set(event.target.value)}
    />
  );
}
