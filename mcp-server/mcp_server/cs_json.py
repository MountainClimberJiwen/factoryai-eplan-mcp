"""JSON output for C# scripts compiled by EPLAN.

EPLAN 2.9 does not reference Newtonsoft.Json in its script compiler, even when
the assembly is loaded in the process. Keep modern installations unchanged by
default and use a self-contained writer for 2.9.
"""

import os
import re


CS_JSON_HELPER = r'''
    private static string _McpJsonEsc(string value)
    {
        var sb = new System.Text.StringBuilder();
        sb.Append((char)34);
        foreach (char ch in value)
        {
            switch (ch)
            {
                case (char)34: sb.Append((char)92).Append((char)34); break;
                case (char)92: sb.Append((char)92).Append((char)92); break;
                case (char)8: sb.Append((char)92).Append('b'); break;
                case (char)9: sb.Append((char)92).Append('t'); break;
                case (char)10: sb.Append((char)92).Append('n'); break;
                case (char)12: sb.Append((char)92).Append('f'); break;
                case (char)13: sb.Append((char)92).Append('r'); break;
                default:
                    if (ch < 32 || ch == 0x2028 || ch == 0x2029)
                    {
                        sb.Append((char)92).Append('u');
                        sb.Append(((int)ch).ToString("x4", System.Globalization.CultureInfo.InvariantCulture));
                    }
                    else sb.Append(ch);
                    break;
            }
        }
        sb.Append((char)34);
        return sb.ToString();
    }

    private static string _McpJson(object value)
    {
        if (value == null) return "null";
        if (value is string || value is char) return _McpJsonEsc(value.ToString());
        if (value is bool) return (bool)value ? "true" : "false";
        var dict = value as System.Collections.IDictionary;
        if (dict != null)
        {
            var items = new System.Collections.Generic.List<string>();
            foreach (System.Collections.DictionaryEntry entry in dict)
                items.Add(_McpJsonEsc(System.Convert.ToString(entry.Key)) + ":" + _McpJson(entry.Value));
            return "{" + string.Join(",", items.ToArray()) + "}";
        }
        var sequence = value as System.Collections.IEnumerable;
        if (sequence != null)
        {
            var items = new System.Collections.Generic.List<string>();
            foreach (object item in sequence) items.Add(_McpJson(item));
            return "[" + string.Join(",", items.ToArray()) + "]";
        }
        if (value is double || value is float)
        {
            double number = System.Convert.ToDouble(value);
            if (double.IsNaN(number) || double.IsInfinity(number)) return "null";
        }
        if (value is System.IFormattable && !(value is System.DateTime))
        {
            var code = System.Type.GetTypeCode(value.GetType());
            if (code >= System.TypeCode.SByte && code <= System.TypeCode.Decimal)
                return ((System.IFormattable)value).ToString(null, System.Globalization.CultureInfo.InvariantCulture);
        }
        return _McpJsonEsc(System.Convert.ToString(value, System.Globalization.CultureInfo.InvariantCulture));
    }
'''

_SERIALIZE = re.compile(
    r"Newtonsoft\.Json\.JsonConvert\.SerializeObject\(\s*([A-Za-z_]\w*)"
    r"\s*(?:,\s*Newtonsoft\.Json\.Formatting\.Indented\s*)?\)"
)
_CLASS = re.compile(r"^[ \t]*(?:(?:public|internal|private|sealed|static|partial|abstract)\s+)*class\s+[A-Za-z_]\w*[^\{]*\{", re.MULTILINE)


def json_mode(target_version=None):
    """Choose 'portable' or 'newtonsoft'; allow an explicit deployment switch."""
    configured = os.environ.get("EPLAN_MCP_JSON_MODE", "auto").strip().lower()
    if configured not in ("auto", "portable", "newtonsoft"):
        raise ValueError("EPLAN_MCP_JSON_MODE must be auto, portable, or newtonsoft")
    if configured != "auto":
        return configured
    return "portable" if str(target_version or "").startswith("2.9") else "newtonsoft"


def prepare_script(source, target_version=None):
    """Replace generated Newtonsoft result writes when portable mode is on."""
    if json_mode(target_version) == "newtonsoft" or "Newtonsoft.Json.JsonConvert.SerializeObject" not in source:
        return source
    converted, count = _SERIALIZE.subn(r"_McpJson(\1)", source)
    if not count or "Newtonsoft.Json.JsonConvert.SerializeObject" in converted:
        raise ValueError("Unsupported Newtonsoft.Json.SerializeObject call in generated script")
    match = _CLASS.search(converted)
    if not match:
        raise ValueError("Cannot insert portable JSON writer: no C# class found")
    return converted[:match.end()] + CS_JSON_HELPER + converted[match.end():]


# Minimal JSON reader for scripts that PARSING a request on 2.9, where the
# compiler does not reference Newtonsoft. Mirrors the JObject/JArray surface the
# ops interpreter uses (object, array, string, number, bool, null) - no LINQ,
# no JSON-path, no writing. Nodes are JNode; JNode["key"] and JNode[int] work.
CS_JSON_READER = r'''
    // ---- portable JSON reader (replaces the Linq parser on 2.9) ------------
    private sealed class JNode : System.Collections.Generic.IEnumerable<JNode>
    {
        public enum NType { Null, Str, Num, Bool, Obj, Arr }
        public NType Type = NType.Null;
        public string Str;
        public double Num;
        public bool Bool;
        public System.Collections.Generic.Dictionary<string, JNode> Obj;
        public System.Collections.Generic.List<JNode> Arr;

        public System.Collections.Generic.IEnumerator<JNode> GetEnumerator()
        {
            if (Arr == null) yield break;
            foreach (JNode e in Arr) yield return e;
        }
        System.Collections.IEnumerator System.Collections.IEnumerable.GetEnumerator()
        {
            return GetEnumerator();
        }

        public JNode this[string key]
        {
            get { if (Obj == null) return null; JNode v; return Obj.TryGetValue(key, out v) ? v : null; }
        }
        public JNode this[int idx]
        {
            get { if (Arr == null || idx < 0 || idx >= Arr.Count) return null; return Arr[idx]; }
        }
        public int Count { get { return Arr == null ? 0 : Arr.Count; } }
        public bool Contains(string key) { return Obj != null && Obj.ContainsKey(key); }

        public static explicit operator string(JNode n) { return n == null || n.Type == NType.Null ? null : n.Str; }
        public static explicit operator double(JNode n) { return n == null ? 0.0 : n.Num; }
        public static explicit operator int(JNode n) { return n == null ? 0 : (int)n.Num; }
        public static explicit operator bool(JNode n) { return n != null && n.Type == NType.Bool && n.Bool; }

        public static JNode Parse(string text)
        {
            var p = new JP(text);
            p.SkipWs();
            JNode n = p.ReadValue();
            return n;
        }

        private sealed class JP
        {
            private readonly string _s; private int _i;
            public JP(string s) { _s = s; _i = 0; }
            public void SkipWs() { while (_i < _s.Length && char.IsWhiteSpace(_s[_i])) _i++; }
            private char Peek() { return _i < _s.Length ? _s[_i] : '\0'; }
            public JNode ReadValue()
            {
                SkipWs();
                char c = Peek();
                if (c == '{') return ReadObj();
                if (c == '[') return ReadArr();
                if (c == '"') { var n = new JNode(); n.Type = JNode.NType.Str; n.Str = ReadStr(); return n; }
                if (c == 't' || c == 'f') { var n = new JNode(); n.Type = JNode.NType.Bool; n.Bool = (_s.Substring(_i, 4) == "true"); _i += (n.Bool ? 4 : 5); return n; }
                if (c == 'n') { _i += 4; return new JNode(); }
                return ReadNum();
            }
            private JNode ReadObj()
            {
                var n = new JNode(); n.Type = JNode.NType.Obj; n.Obj = new System.Collections.Generic.Dictionary<string, JNode>();
                _i++; SkipWs();
                if (Peek() == '}') { _i++; return n; }
                while (true)
                {
                    SkipWs(); string k = ReadStr(); SkipWs();
                    _i++; JNode v = ReadValue(); n.Obj[k] = v; SkipWs();
                    char c = Peek();
                    if (c == ',') { _i++; continue; }
                    if (c == '}') { _i++; break; }
                    throw new Exception("JSON: expected ',' or '}'");
                }
                return n;
            }
            private JNode ReadArr()
            {
                var n = new JNode(); n.Type = JNode.NType.Arr; n.Arr = new System.Collections.Generic.List<JNode>();
                _i++; SkipWs();
                if (Peek() == ']') { _i++; return n; }
                while (true)
                {
                    n.Arr.Add(ReadValue()); SkipWs();
                    char c = Peek();
                    if (c == ',') { _i++; continue; }
                    if (c == ']') { _i++; break; }
                    throw new Exception("JSON: expected ',' or ']'");
                }
                return n;
            }
            private string ReadStr()
            {
                var sb = new System.Text.StringBuilder();
                _i++;
                while (_i < _s.Length)
                {
                    char c = _s[_i++];
                    if (c == '"') break;
                    if (c == '\\')
                    {
                        char e = _s[_i++];
                        switch (e)
                        {
                            case '"': sb.Append('"'); break;
                            case '\\': sb.Append('\\'); break;
                            case '/': sb.Append('/'); break;
                            case 'b': sb.Append('\b'); break;
                            case 't': sb.Append('\t'); break;
                            case 'n': sb.Append('\n'); break;
                            case 'f': sb.Append('\f'); break;
                            case 'r': sb.Append('\r'); break;
                            case 'u': sb.Append((char)int.Parse(_s.Substring(_i, 4), System.Globalization.NumberStyles.HexNumber)); _i += 4; break;
                            default: sb.Append(e); break;
                        }
                    }
                    else sb.Append(c);
                }
                return sb.ToString();
            }
            private JNode ReadNum()
            {
                int start = _i;
                while (_i < _s.Length && "-0123456789.eE+".IndexOf(_s[_i]) >= 0) _i++;
                var n = new JNode(); n.Type = JNode.NType.Num;
                n.Num = double.Parse(_s.Substring(start, _i - start), System.Globalization.CultureInfo.InvariantCulture);
                return n;
            }
        }
    }
'''
