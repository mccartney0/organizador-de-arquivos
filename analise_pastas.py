"""Análise de armazenamento somente por metadados, independente do índice de arquivos."""
from __future__ import annotations

import csv
import json
import os
import queue
import shutil
import threading
import time
from pathlib import Path
from tkinter import BOTH, END, LEFT, X, BooleanVar, StringVar, filedialog, messagebox, ttk

DEPENDENCIAS_IGNORADAS = {"node_modules", "bower_components", "vendor", ".venv", "venv",
                         "__pycache__", "pods", ".next", ".nuxt"}
POLITICA_ANALISE = 2


def ignorar_pasta(caminho):
    path = Path(caminho)
    windows = os.path.abspath(os.environ.get("WINDIR", r"C:\Windows"))
    return (path.name.casefold() in DEPENDENCIAS_IGNORADAS
            or os.path.normcase(os.path.abspath(caminho)) == os.path.normcase(windows))


def tamanho(valor):
    for unidade in ("B", "KB", "MB", "GB", "TB", "PB"):
        if valor < 1024 or unidade == "PB":
            return f"{valor:,.2f} {unidade}".replace(",", "_").replace(".", ",").replace("_", ".")
        valor /= 1024


def observacao(caminho):
    partes = tuple(p.casefold() for p in Path(caminho).parts)
    nome = partes[-1] if partes else ""
    if "windows" in partes or nome in {"program files", "program files (x86)", "programdata", "recovery", "system volume information"}:
        return "Sistema/programas: gerenciar pelo Windows ou desinstalador."
    if ".git" in partes:
        return "Histórico Git: não apagar; contém versões e alterações do projeto."
    if "docker" in partes:
        return "Docker: pode conter imagens, containers e bancos; revisar pelo Docker."
    if "temp" in partes or nome == "tmp":
        return "Temporários: conferir uso atual; pode conter trabalho ainda necessário."
    if nome == "library" and (Path(caminho).parent / "ProjectSettings").is_dir():
        return "Cache Unity: recriado ao importar; fechar Unity antes de limpar."
    if nome in {"npm-cache", ".npm", ".gradle", ".m2", "unitybuildcaches", "dxcache", "glcache", "beecache", "__pycache__", ".cache"} or any(p in {"npm-cache", ".gradle", "unitybuildcaches", "dxcache"} for p in partes):
        return "Cache/dependências: pode ser recriado; próxima execução pode demorar."
    if "node_modules" in partes:
        return "Dependências Node: reinstalar com o gerenciador do projeto."
    if nome == "downloads":
        return "Downloads: revisar instaladores e arquivos; pode conter programas em uso."
    if nome == ".codex" or ".codex" in partes:
        return "Codex: pode conter histórico, configurações, plugins e ambientes."
    if "onedrive" in partes:
        return "OneDrive: tamanho lógico pode incluir arquivos somente na nuvem."
    if nome in {"assets", "sourceart", "projetos", "projects"}:
        return "Arquivos de projeto: preservar originais; revisar antes de mover."
    return "Revisar conteúdo e uso antes de decidir mover ou remover."


def redirecionado(info):
    # Name-surrogate inclui junctions/symlinks; placeholders OneDrive não são links.
    return bool(getattr(info, "st_reparse_tag", 0) & 0x20000000)


def analisar(raiz, cancelar=None, progresso=None):
    cancelar = cancelar or threading.Event()
    raiz = os.path.abspath(raiz)
    if os.path.islink(raiz) or redirecionado(os.lstat(raiz)):
        raise ValueError("Escolha a pasta de destino real, em vez de um vínculo/junction.")
    if not os.path.isdir(raiz):
        raise ValueError("Escolha uma pasta ou unidade válida.")
    if ignorar_pasta(raiz):
        raise ValueError("Essa pasta de sistema/dependências está excluída desta análise.")
    registros = {raiz: dict(path=raiz, parent=None, size=0, direct_size=0,
                            files=0, errors=0, links=0)}
    pendentes = [(raiz, None)]
    arquivos = erros = links = ignoradas = 0
    ultimo = 0
    while pendentes and not cancelar.is_set():
        caminho, pai = pendentes.pop()
        registro = dict(path=caminho, parent=pai, size=0, direct_size=0,
                        files=0, errors=0, links=0)
        registros[caminho] = registro
        try:
            with os.scandir(caminho) as entradas:
                for entrada in entradas:
                    if cancelar.is_set():
                        break
                    try:
                        info = entrada.stat(follow_symlinks=False)
                        if entrada.is_symlink() or redirecionado(info):
                            registro["links"] += 1
                            links += 1
                        elif entrada.is_dir(follow_symlinks=False):
                            if ignorar_pasta(entrada.path):
                                ignoradas += 1
                            else:
                                pendentes.append((entrada.path, caminho))
                        elif entrada.is_file(follow_symlinks=False):
                            registro["size"] += info.st_size
                            registro["direct_size"] += info.st_size
                            registro["files"] += 1
                            arquivos += 1
                    except OSError:
                        registro["errors"] += 1
                        erros += 1
                    agora = time.monotonic()
                    if progresso and agora - ultimo >= 0.3:
                        progresso(arquivos, len(registros), caminho)
                        ultimo = agora
        except OSError:
            registro["errors"] += 1
            erros += 1
    # Pais são inseridos antes dos descendentes; cada arquivo soma uma vez por ancestral.
    for registro in reversed(list(registros.values())):
        pai = registros.get(registro["parent"])
        if pai:
            for chave in ("size", "files", "errors", "links"):
                pai[chave] += registro[chave]
    return dict(root=raiz, date=time.strftime("%d/%m/%Y %H:%M:%S"),
                canceled=cancelar.is_set(), errors=erros, links=links,
                ignored=ignoradas, policy=POLITICA_ANALISE,
                rows=list(registros.values()))


class AbaPastas(ttk.Frame):
    def __init__(self, master, caminho_atual):
        super().__init__(master, padding=8)
        self.caminho_atual = caminho_atual
        self.worker = None
        self.cancelar = threading.Event()
        self.eventos = queue.Queue()
        self.resultado = None
        self.atual = ""
        self.linhas = {}
        self.ordenacao = ("size", True)
        self.todos = BooleanVar(value=False)
        self.busca = StringVar()
        self.status = StringVar(value="Escolha uma pasta acima ou uma unidade e clique em Medir pastas.")
        self.resumo = StringVar(value="Nenhuma medição. Windows e dependências de projetos são ignorados.")
        self.local = StringVar()
        self.disco = StringVar()
        self.snapshot = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "OrganizadorHD" / "pastas.json"
        self.montar()
        self.after(120, self.receber)

    def montar(self):
        acoes = ttk.Frame(self)
        acoes.pack(fill=X, pady=(0, 8))
        self.iniciar = ttk.Button(acoes, text="Medir pastas da seleção", command=self.iniciar_selecao)
        self.iniciar.pack(side=LEFT)
        self.unidades = ttk.Combobox(acoes, state="readonly", width=9,
                                    values=[f"{chr(c)}:\\" for c in range(65, 91) if os.path.isdir(f"{chr(c)}:\\")])
        self.unidades.pack(side=LEFT, padx=6)
        if self.unidades["values"]:
            self.unidades.set(self.unidades["values"][0])
        self.medir_disco = ttk.Button(acoes, text="Medir unidade", command=lambda: self.comecar(self.unidades.get()))
        self.medir_disco.pack(side=LEFT)
        self.parar = ttk.Button(acoes, text="Parar medição", command=self.cancelar.set, state="disabled")
        self.parar.pack(side=LEFT, padx=6)
        ttk.Button(acoes, text="Último relatório", command=self.carregar).pack(side=LEFT)
        ttk.Button(acoes, text="Exportar pastas CSV", command=self.exportar).pack(side=LEFT, padx=6)
        ttk.Label(self, textvariable=self.disco).pack(fill=X)
        ttk.Label(self, textvariable=self.resumo, wraplength=1250).pack(fill=X, pady=5)
        navegacao = ttk.Frame(self)
        navegacao.pack(fill=X, pady=5)
        ttk.Button(navegacao, text="↑ Pasta acima", command=self.subir).pack(side=LEFT)
        ttk.Button(navegacao, text="Raiz medida", command=self.ir_raiz).pack(side=LEFT, padx=6)
        ttk.Button(navegacao, text="Abrir no Explorer", command=self.abrir).pack(side=LEFT)
        ttk.Button(navegacao, text="Copiar caminho", command=self.copiar).pack(side=LEFT, padx=6)
        ttk.Checkbutton(navegacao, text="Ranking de todas as subpastas", variable=self.todos, command=self.atualizar).pack(side=LEFT)
        ttk.Label(navegacao, text="Buscar:").pack(side=LEFT, padx=(12, 4))
        entrada = ttk.Entry(navegacao, textvariable=self.busca, width=24)
        entrada.pack(side=LEFT)
        entrada.bind("<Return>", lambda _: self.atualizar())
        ttk.Button(navegacao, text="Filtrar", command=self.atualizar).pack(side=LEFT, padx=4)
        ttk.Label(self, textvariable=self.local, wraplength=1250).pack(fill=X, pady=4)
        tabela = ttk.Frame(self)
        tabela.pack(fill=BOTH, expand=True)
        colunas = (("path", "Pasta / caminho", 400), ("size", "Tamanho ↓", 115),
                   ("percent", "% da raiz", 85), ("files", "Arquivos", 90), ("note", "Observação", 540))
        self.arvore = ttk.Treeview(tabela, columns=[c[0] for c in colunas], show="headings", selectmode="browse")
        for chave, titulo, largura in colunas:
            self.arvore.heading(chave, text=titulo, command=lambda c=chave: self.ordenar(c))
            self.arvore.column(chave, width=largura, minwidth=70, anchor="w")
        vertical = ttk.Scrollbar(tabela, orient="vertical", command=self.arvore.yview)
        horizontal = ttk.Scrollbar(tabela, orient="horizontal", command=self.arvore.xview)
        self.arvore.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.arvore.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        tabela.rowconfigure(0, weight=1)
        tabela.columnconfigure(0, weight=1)
        self.arvore.bind("<Double-1>", lambda _: self.entrar())
        self.progresso = ttk.Progressbar(self, mode="indeterminate")
        self.progresso.pack(fill=X, pady=(8, 4))
        ttk.Label(self, textvariable=self.status, wraplength=1250).pack(fill=X)
        ttk.Label(self, text="Somente leitura • Tamanho inclui descendentes: não some pais e filhos. "
                  "Windows, node_modules, vendor, ambientes Python, Pods, .next e .nuxt não entram na lista nem nos totais. "
                  "Links/junctions não são seguidos. Tamanho lógico pode diferir do espaço ocupado.",
                  wraplength=1250).pack(fill=X, pady=(4, 0))

    def ocupacao(self, caminho):
        try:
            volume = Path(caminho).anchor
            total, usado, livre = shutil.disk_usage(volume)
            self.disco.set(f"Unidade {volume} • {tamanho(usado)} usados de {tamanho(total)} • "
                           f"{tamanho(livre)} livres • {usado / total:.1%} ocupado")
        except OSError:
            self.disco.set("Espaço da unidade indisponível.")

    def iniciar_selecao(self):
        self.comecar(self.caminho_atual())

    def comecar(self, caminho):
        if self.worker and self.worker.is_alive():
            return
        if not caminho or not os.path.isdir(caminho):
            messagebox.showinfo("Pastas mais pesadas", "Escolha uma pasta acima ou uma unidade.")
            return
        self.cancelar.clear()
        self.iniciar.configure(state="disabled")
        self.medir_disco.configure(state="disabled")
        self.parar.configure(state="normal")
        self.progresso.start(15)
        self.ocupacao(caminho)
        self.status.set("Medindo pastas em segundo plano, sem abrir o conteúdo dos arquivos…")
        self.worker = threading.Thread(target=self.executar, args=(caminho,), daemon=True)
        self.worker.start()

    def executar(self, caminho):
        try:
            resultado = analisar(caminho, self.cancelar,
                                 lambda *dados: self.eventos.put(("progress", dados)))
            aviso = ""
            try:
                self.snapshot.parent.mkdir(parents=True, exist_ok=True)
                temporario = self.snapshot.with_suffix(".tmp")
                temporario.write_text(json.dumps(resultado, ensure_ascii=False), encoding="utf-8")
                temporario.replace(self.snapshot)
            except OSError as exc:
                aviso = f" Não foi possível salvar o relatório: {exc}"
            self.eventos.put(("done", resultado, aviso))
        except Exception as exc:
            self.eventos.put(("error", str(exc)))

    def receber(self):
        try:
            while True:
                evento = self.eventos.get_nowait()
                if evento[0] == "progress":
                    arquivos, pastas, caminho = evento[1]
                    self.status.set(f"{arquivos:,} arquivos • {pastas:,} pastas • {caminho}")
                else:
                    self.progresso.stop()
                    self.iniciar.configure(state="normal")
                    self.medir_disco.configure(state="normal")
                    self.parar.configure(state="disabled")
                    if evento[0] == "error":
                        self.status.set(f"Falha na medição: {evento[1]}")
                    else:
                        self.resultado = evento[1]
                        self.atual = self.resultado["root"]
                        self.todos.set(False)
                        self.busca.set("")
                        self.ocupacao(self.atual)
                        self.atualizar()
                        self.status.set(("Medição interrompida — resultado parcial." if self.resultado["canceled"]
                                         else "Medição concluída. Dê duplo clique em uma pasta para detalhar.") + evento[2])
        except queue.Empty:
            pass
        self.after(120, self.receber)

    def carregar(self):
        if self.worker and self.worker.is_alive():
            return
        try:
            resultado = json.loads(self.snapshot.read_text(encoding="utf-8"))
            if resultado.get("policy") != POLITICA_ANALISE:
                raise ValueError("Refaça a medição para aplicar as exclusões de Windows e dependências.")
            if not isinstance(resultado.get("rows"), list) or not resultado["root"]:
                raise ValueError("Formato de relatório inválido")
            self.resultado = resultado
            self.atual = resultado["root"]
            self.busca.set("")
            self.todos.set(False)
            self.ocupacao(self.atual)
            self.atualizar()
            self.status.set("Relatório salvo carregado. Faça nova medição para atualizar os tamanhos.")
        except (OSError, ValueError, KeyError) as exc:
            messagebox.showinfo("Pastas mais pesadas", f"Nenhum relatório válido disponível: {exc}")

    def nota(self, linha):
        nota = observacao(linha["path"])
        if linha["errors"]:
            nota += f" Parcial: {linha['errors']} falha(s) de acesso/leitura."
        if linha["links"]:
            nota += f" {linha['links']} vínculo(s) ignorado(s)."
        return nota

    def filtradas(self):
        if not self.resultado:
            return []
        busca = self.busca.get().casefold().strip()
        linhas = [r for r in self.resultado["rows"] if
                  (r["parent"] is not None if self.todos.get() else r["parent"] == self.atual)
                  and (not busca or busca in r["path"].casefold())]
        coluna, reverso = self.ordenacao
        chave = "size" if coluna == "percent" else coluna
        linhas.sort(key=lambda r: self.nota(r).casefold() if chave == "note" else
                    r[chave].casefold() if chave == "path" else r[chave], reverse=reverso)
        return linhas

    def atualizar(self):
        self.arvore.delete(*self.arvore.get_children())
        self.linhas.clear()
        if not self.resultado:
            return
        raiz = next(r for r in self.resultado["rows"] if r["path"] == self.resultado["root"])
        atual = next((r for r in self.resultado["rows"] if r["path"] == self.atual), raiz)
        parcial = self.resultado["canceled"] or self.resultado["errors"]
        self.resumo.set(f"{'PARCIAL • ' if parcial else ''}{self.resultado['date']} • Raiz: {self.resultado['root']} • "
                        f"{tamanho(raiz['size'])} • {raiz['files']:,} arquivos • {len(self.resultado['rows']):,} pastas • "
                        f"{self.resultado['errors']} falhas • {self.resultado['links']} vínculos ignorados • "
                        f"{self.resultado.get('ignored', 0)} pastas de sistema/dependências excluídas")
        linhas = self.filtradas()
        self.local.set(f"{'Ranking global' if self.todos.get() else self.atual} • {len(linhas):,} pastas "
                      f"(até 1.000 exibidas; CSV inclui todas as filtradas) • "
                      f"Arquivos diretos nesta pasta: {tamanho(atual['direct_size'])}")
        for linha in linhas[:1000]:
            percentual = linha["size"] / raiz["size"] if raiz["size"] else 0
            item = self.arvore.insert("", END, values=(linha["path"], tamanho(linha["size"]),
                                      f"{percentual:.1%}", f"{linha['files']:,}", self.nota(linha)))
            self.linhas[item] = linha
        for chave in ("path", "size", "percent", "files", "note"):
            titulo = {"path": "Pasta / caminho", "size": "Tamanho", "percent": "% da raiz", "files": "Arquivos", "note": "Observação"}[chave]
            self.arvore.heading(chave, text=titulo + ((" ↓" if self.ordenacao[1] else " ↑") if chave == self.ordenacao[0] else ""))

    def ordenar(self, coluna):
        self.ordenacao = (coluna, not self.ordenacao[1] if self.ordenacao[0] == coluna else coluna in {"size", "files", "percent"})
        self.atualizar()

    def selecionada(self):
        itens = self.arvore.selection()
        return self.linhas.get(itens[0]) if itens else None

    def entrar(self):
        linha = self.selecionada()
        if linha:
            self.atual = linha["path"]
            self.todos.set(False)
            self.busca.set("")
            self.atualizar()

    def subir(self):
        if self.resultado and self.atual != self.resultado["root"]:
            self.atual = str(Path(self.atual).parent)
            self.todos.set(False)
            self.busca.set("")
            self.atualizar()

    def ir_raiz(self):
        if self.resultado:
            self.atual = self.resultado["root"]
            self.todos.set(False)
            self.busca.set("")
            self.atualizar()

    def abrir(self):
        linha = self.selecionada()
        if linha:
            try:
                os.startfile(linha["path"])
            except OSError as exc:
                messagebox.showerror("Abrir pasta", str(exc))

    def copiar(self):
        linha = self.selecionada()
        if linha:
            self.clipboard_clear()
            self.clipboard_append(linha["path"])
            self.status.set("Caminho copiado.")

    def exportar(self):
        if not self.resultado:
            messagebox.showinfo("Pastas mais pesadas", "Meça uma pasta ou carregue o último relatório.")
            return
        destino = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")], initialfile="pastas_mais_pesadas.csv")
        if not destino:
            return
        try:
            with open(destino, "w", encoding="utf-8-sig", newline="") as arquivo:
                escritor = csv.writer(arquivo, delimiter=";")
                escritor.writerow(["Pasta", "Tamanho bytes", "Tamanho", "Arquivos", "Observação", "Medição", "Resultado parcial", "Raiz"])
                for linha in self.filtradas():
                    # Evita interpretar caminhos ou observações como fórmulas no Excel.
                    caminho = linha["path"]
                    if caminho.startswith(("=", "+", "-", "@")):
                        caminho = "'" + caminho
                    escritor.writerow([caminho, linha["size"], tamanho(linha["size"]), linha["files"], self.nota(linha), self.resultado["date"],
                                       bool(self.resultado["canceled"] or linha["errors"]), self.resultado["root"]])
            self.status.set("CSV de pastas exportado com todos os resultados filtrados.")
        except OSError as exc:
            messagebox.showerror("Exportar pastas", str(exc))
