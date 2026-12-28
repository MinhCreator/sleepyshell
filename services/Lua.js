.pragma library

// Text that goes into Lua the shell writes or sends to Hyprland (sleepybinds.lua, dispatches). One escaper for every
// writer, so a name or command from outside (a workspace name, a pasted command) cannot end the string early or
// break the line it sits on.

// a double-quoted Lua string holding exactly s: backslash and quote escaped, newline and carriage return as \n and
// \r, every other control character as a decimal escape
function str(s) {
    let out = "";
    for (const ch of String(s)) {
        const c = ch.codePointAt(0);
        if (ch === "\\")
            out += "\\\\";
        else if (ch === '"')
            out += '\\"';
        else if (ch === "\n")
            out += "\\n";
        else if (ch === "\r")
            out += "\\r";
        // three digits, so a digit that follows is never read as part of the escape
        else if (c < 32 || c === 127)
            out += "\\" + String(c).padStart(3, "0");
        else
            out += ch;
    }
    return '"' + out + '"';
}

// the text of a Lua short string's body (no quotes), escapes undone: the reverse of str(), so a command written
// by the shell reads back unchanged
function unstr(body) {
    const named = { n: "\n", r: "\r", t: "\t", a: "\u0007", b: "\b", f: "\f", v: "\v" };
    return String(body).replace(/\\(\d{1,3}|.)/g, (m, e) => {
        if (/^\d+$/.test(e))
            return String.fromCharCode(Number(e));
        return named[e] ?? e;
    });
}

// Lua text with its comments and strings told apart, so code is never looked for inside them. Both answers are as long
// as the text, so a place in one is the same place in the others. `clean`: every comment is spaces. `code`: also every
// string is "___", whichever way it is written. A line end inside a comment or a string is no "\n" in `code`.
function scan(text) {
    const s = String(text);
    const re = /--(?:\[(=*)\[)?|["']|\[(=*)\[/g;
    let clean = "", code = "", at = 0, m;
    while ((m = re.exec(s)) !== null) {
        const level = m[1] ?? m[2];
        const comment = m[0].startsWith("--");
        let end;
        if (level !== undefined) {
            end = s.indexOf("]" + level + "]", re.lastIndex);
            end = end < 0 ? s.length : end + level.length + 2;
        } else if (comment) {
            end = s.indexOf("\n", re.lastIndex);
            end = end < 0 ? s.length : end;
        } else {
            for (end = re.lastIndex; end < s.length && s[end] !== m[0] && s[end] !== "\n"; end++)
                if (s[end] === "\\")
                    end++;
            end = Math.min(s[end] === m[0] ? end + 1 : end, s.length);
        }
        const size = end - m.index;
        const before = s.slice(at, m.index);
        clean += before + (comment ? " ".repeat(size) : s.slice(m.index, end));
        code += before + (comment ? " ".repeat(size) : size < 2 ? "_" : '"' + "_".repeat(size - 2) + '"');
        at = re.lastIndex = end;
    }
    return { clean: clean + s.slice(at), code: code + s.slice(at) };
}

// the text of an expression that is one string and nothing else ("a", 'a' or [[a]]), or null
function literal(expr) {
    const s = String(expr).trim();
    if (!/^"_*"$/.test(scan(s).code))
        return null;
    const long = /^\[=*\[/.exec(s);
    // Lua leaves out a line end right after the opening brackets
    return long ? s.slice(long[0].length, -long[0].length).replace(/^\r?\n/, "") : unstr(s.slice(1, -1));
}

// is the call at start..end of `code` (from scan()) a statement of its own, so the text without it means the same? Lua reads
// on over line ends: `local h =` before the call, or `:name()` or `(` after it, makes it part of something else. When
// that is not clear the answer is no.
function standsAlone(code, start, end) {
    let p = start - 1;
    while (p >= 0 && /\s/.test(code[p]))
        p--;
    const before = code.slice(Math.max(0, p - 9), p + 1);
    const next = /\S/g;
    next.lastIndex = end;
    const m = next.exec(code);
    const after = m ? code.slice(m.index, m.index + 4) : "";
    return /(^|[\w;)\]}"])$/.test(before) && !/\b(and|or|not|return|in|if|while|until|elseif|local|function|goto)$/.test(before)
        && /^($|[;\w])/.test(after) && !/^(and|or)\b/.test(after);
}

// does the file with this `code` (from scan()) end in a `return` of its own? Lua takes no statement after it, so nothing
// can be added at the end. A `return` inside a function or another block does not count.
function endsInReturn(code) {
    let depth = 0;
    for (const word of code.match(/\b(function|do|if|repeat|end|until|return)\b/g) ?? []) {
        if (word === "return") {
            if (depth === 0)
                return true;
        } else {
            depth += word === "end" || word === "until" ? -1 : 1;
        }
    }
    return false;
}
