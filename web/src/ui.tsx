import { Fragment, useEffect, useState, type MouseEvent, type ReactNode } from "react";

// The public site lives in a folder of its address, "/relay/". Inside the app every path starts at "/".
const BASE = import.meta.env.BASE_URL.replace(/\/$/, "");
const here = () => (location.pathname.startsWith(BASE) ? location.pathname.slice(BASE.length) : location.pathname) || "/";

export function navigate(path: string) {
  history.pushState(null, "", BASE + path);
  dispatchEvent(new PopStateEvent("popstate"));
  scrollTo(0, 0);
}
export function usePath() {
  const [path, setPath] = useState(here);
  useEffect(() => {
    const update = () => setPath(here());
    addEventListener("popstate", update);
    return () => removeEventListener("popstate", update);
  }, []);
  return path;
}
export function Link({ to, className, children }: { to: string; className?: string; children: ReactNode }) {
  const click = (e: MouseEvent) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
    e.preventDefault();
    navigate(to);
  };
  return <a href={BASE + to} className={className} onClick={click}>{children}</a>;
}
export function useTitle(title: string) {
  useEffect(() => { document.title = title; }, [title]);
}

/** A small, safe subset of Markdown. It builds elements, so pack text can never inject HTML. */
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`|\[[^\]]+\]\(https:\/\/[^\s)]+\))/g).map((part, i) => {
    if (/^\*\*.+\*\*$/s.test(part)) return <strong key={i}>{part.slice(2, -2)}</strong>;
    if (/^\*.+\*$/s.test(part)) return <em key={i}>{part.slice(1, -1)}</em>;
    if (/^`.+`$/s.test(part)) return <code key={i}>{part.slice(1, -1)}</code>;
    const link = /^\[(.+)\]\((https:.+)\)$/s.exec(part);
    if (link) return <a key={i} href={link[2]} target="_blank" rel="noopener noreferrer">{link[1]}</a>;
    return <Fragment key={i}>{part}</Fragment>;
  });
}
export function Markdown({ text }: { text: string }) {
  return <>{text.trim().split(/\n\s*\n/).map((block, i) => {
    const lines = block.split("\n");
    if (lines.every((l) => /^- /.test(l))) return <ul key={i}>{lines.map((l, j) => <li key={j}>{inline(l.slice(2))}</li>)}</ul>;
    if (/^### /.test(block)) return <h3 key={i}>{inline(block.slice(4))}</h3>;
    if (lines.every((l) => /^> /.test(l))) return <p key={i} className="formula">{inline(lines.map((l) => l.slice(2)).join(" "))}</p>;
    return <p key={i}>{inline(block)}</p>;
  })}</>;
}
