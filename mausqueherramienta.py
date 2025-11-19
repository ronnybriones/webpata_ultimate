import re
import os
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
WEB_FILE = os.path.join(ROOT, 'webpayta.py')

if not os.path.isfile(WEB_FILE):
    print("No se encontró webpayta.py en:", WEB_FILE)
    sys.exit(1)

with open(WEB_FILE, 'r', encoding='utf-8') as f:
    src = f.read()

# encontrar decoradores @app.route(...) y función siguiente
route_pattern = re.compile(r"@app\.route\(\s*([^)]+)\)\s*\n\s*def\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(", re.MULTILINE)
routes = []
for m in route_pattern.finditer(src):
    route_args = m.group(1).strip()
    func = m.group(2).strip()
    # extraer la(s) rutas/endpoint strings entre comillas dentro de route_args
    string_literals = re.findall(r"['\"]([^'\"]+)['\"]", route_args)
    routes.append({'func': func, 'literals': string_literals, 'decor': route_args})

print(f"Analizando {len(routes)} rutas definidas en webpayta.py\n")

# buscar referencias en todos los archivos (excluir .git, venv)
matches = {}
for r in routes:
    matches[r['func']] = {'by_funcname': [], 'by_route': [], 'by_url_for': []}

for root, dirs, files in os.walk(ROOT):
    # excluir entornos y .git
    dirs[:] = [d for d in dirs if d not in ('.git', 'venv', '__pycache__', 'env', '.idea', '.vscode')]
    for file in files:
        path = os.path.join(root, file)
        # ignorar archivos binarios grandes
        if path.endswith(('.pyc', '.sqlite', '.db', '.png', '.jpg', '.jpeg', '.gif')): 
            continue
        try:
            with open(path, 'r', encoding='utf-8', errors='ignore') as fh:
                text = fh.read()
        except Exception:
            continue

        for r in routes:
            # skip the definition in webpayta.py itself
            if os.path.abspath(path) == os.path.abspath(WEB_FILE):
                continue
            # búsqueda por nombre de función (e.g. url_for or direct call)
            if re.search(r'\b' + re.escape(r['func']) + r'\b', text):
                matches[r['func']]['by_funcname'].append(path)
            # búsqueda por cada literal route string
            for lit in r['literals']:
                if lit and lit in text:
                    matches[r['func']]['by_route'].append((lit, path))
            # búsqueda por url_for('func') o url_for("func")
            if re.search(r"url_for\(\s*['\"]" + re.escape(r['func']) + r"['\"]", text):
                matches[r['func']]['by_url_for'].append(path)

# imprimir resultados
for r in routes:
    func = r['func']
    print(f"Ruta -> func: {func}")
    print(f"  decor args: {r['decor']}")
    if r['literals']:
        print(f"  literals: {r['literals']}")
    bfn = matches[func]['by_funcname']
    br = matches[func]['by_route']
    bu = matches[func]['by_url_for']
    if not (bfn or br or bu):
        print("  -> NO REFERENCIAS EN EL REPO (posible candidata a eliminar)")
    else:
        if bu:
            print("  url_for references:")
            for p in sorted(set(bu)):
                print("    -", os.path.relpath(p, ROOT))
        if br:
            print("  route literal references:")
            for lit, p in sorted(set(br)):
                print("    -", lit, "in", os.path.relpath(p, ROOT))
        if bfn:
            print("  text references (funcname found):")
            for p in sorted(set(bfn)):
                print("    -", os.path.relpath(p, ROOT))
    print()