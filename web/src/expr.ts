// Safe arithmetic for "explore" blocks: same grammar as server/relay/expr.py,
// and both are tested against packs/expr-vectors.json.
const FUNCTIONS = new Map<string, [number, (...args: number[]) => number]>([
  ["sqrt", [1, Math.sqrt]], ["exp", [1, Math.exp]], ["ln", [1, Math.log]], ["log10", [1, Math.log10]],
  ["sin", [1, Math.sin]], ["cos", [1, Math.cos]], ["abs", [1, Math.abs]], ["min", [2, Math.min]], ["max", [2, Math.max]],
]);
const TOKEN = /\s*(?:(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|([A-Za-z_]\w*)|([-+*/^(),]))/y;

export class ExprError extends Error {}

type Token = { kind: "num" | "name" | "sym"; text: string };

function tokenize(source: string): Token[] {
  if (source.length > 300) throw new ExprError("formula is too long");
  source = source.trimEnd();
  const tokens: Token[] = [];
  TOKEN.lastIndex = 0;
  while (TOKEN.lastIndex < source.length) {
    const match = TOKEN.exec(source);
    if (!match) throw new ExprError("unexpected character");
    const [, num, name, sym] = match;
    tokens.push(num ? { kind: "num", text: num } : name ? { kind: "name", text: name } : { kind: "sym", text: sym! });
  }
  return tokens;
}

export function evaluate(source: string, variables: Record<string, number>): number {
  const tokens = tokenize(source);
  let pos = 0;
  let depth = 0;
  const peek = (symbol: string) => tokens[pos]?.kind === "sym" && tokens[pos]!.text === symbol;
  const finite = (value: number) => {
    if (!Number.isFinite(value)) throw new ExprError("result is not a finite number");
    return value;
  };

  function expr(): number {
    let value = term();
    while (peek("+") || peek("-")) {
      const op = tokens[pos++]!.text;
      const right = term();
      value = op === "+" ? value + right : value - right;
    }
    return value;
  }
  function term(): number {
    let value = unary();
    while (peek("*") || peek("/")) {
      const op = tokens[pos++]!.text;
      const right = unary();
      value = op === "*" ? value * right : finite(value / right);
    }
    return value;
  }
  function unary(): number {
    if (++depth > 40) throw new ExprError("formula is nested too deeply");
    try {
      if (peek("-")) {
        pos++;
        return -unary();
      }
      const base = atom();
      if (!peek("^")) return base;
      pos++;
      return finite(base ** unary());
    } finally {
      depth--;
    }
  }
  function atom(): number {
    const token = tokens[pos++];
    if (!token) throw new ExprError("formula ends too early");
    if (token.kind === "num") return Number(token.text);
    if (token.kind === "name") {
      if (peek("(")) {
        const found = FUNCTIONS.get(token.text);
        if (!found) throw new ExprError(`unknown function '${token.text}'`);
        pos++;
        const args = [expr()];
        while (peek(",")) {
          pos++;
          args.push(expr());
        }
        if (!peek(")")) throw new ExprError("expected ')'");
        pos++;
        if (args.length !== found[0]) throw new ExprError(`${token.text}() takes ${found[0]} argument(s)`);
        return finite(found[1](...args));
      }
      if (Object.hasOwn(variables, token.text)) return variables[token.text]!;
      if (token.text === "pi") return Math.PI;
      throw new ExprError(`unknown name '${token.text}'`);
    }
    if (token.text === "(") {
      const value = expr();
      if (!peek(")")) throw new ExprError("expected ')'");
      pos++;
      return value;
    }
    throw new ExprError(`unexpected '${token.text}'`);
  }

  const value = expr();
  if (pos !== tokens.length) throw new ExprError("unexpected text after the formula");
  return finite(value);
}
