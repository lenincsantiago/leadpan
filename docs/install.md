# Instalar o Leadpan / Install Leadpan

**pt-BR** · [English below](#english)

## Instalar

O Leadpan precisa de **Python 3.10 ou mais novo**. A forma mais simples é o `pipx`, que instala o programa isolado e cria o comando `leadpan`.

**1. Instale o `pipx` (uma vez só):**

- Linux (Debian/Ubuntu): `sudo apt install pipx && pipx ensurepath`
- macOS: `brew install pipx && pipx ensurepath`
- Windows: `py -m pip install --user pipx` e depois `py -m pipx ensurepath`

Feche e abra o terminal de novo. Outros sistemas: <https://pipx.pypa.io/stable/installation/>.

**2. Instale o Leadpan:**

```bash
pipx install git+https://github.com/lenincsantiago/leadpan
```

**3. Abra:**

```bash
leadpan
```

O navegador abre em `http://127.0.0.1:8765`. Para parar, aperte `Ctrl+C` no terminal.

`pip install git+https://github.com/lenincsantiago/leadpan` também funciona (de preferência dentro de um ambiente virtual).

## Atualizar e desinstalar

```bash
pipx upgrade leadpan
pipx uninstall leadpan
```

Atualizar e desinstalar **não apagam os seus dados** (veja abaixo). `leadpan --version` mostra a versão instalada.

## Onde ficam os seus dados

| Sistema | Pasta |
|---|---|
| Linux | `~/.local/share/leadpan` (ou `$XDG_DATA_HOME/leadpan`, se definida) |
| macOS | `~/Library/Application Support/Leadpan` |
| Windows | `%APPDATA%\Leadpan` |

Dentro dela: `leadpan.db` (o banco) e `backups/` (uma cópia por dia de uso, as 7 últimas). O Leadpan mostra a pasta em uso quando abre (`Dados em: ...`). Para apagar tudo de vez, feche o Leadpan e apague essa pasta.

Opções do comando: `--data-dir PASTA` usa outra pasta de dados; `--port N` muda a porta (padrão 8765); `--no-browser` não abre o navegador.

Rodando **do código-fonte** (`git clone` + `python3 -m leadpan`), os dados ficam em `data/`, ao lado do código.

## Problemas comuns

- **"Nao consegui usar a porta 8765":** outro programa (ou outro Leadpan aberto) usa a porta. Feche-o ou use `--port 8766`.
- **`pipx: command not found`:** rode `pipx ensurepath`, feche e abra o terminal.
- **Erro de versão do Python:** confira com `python3 --version`; precisa ser 3.10 ou mais novo.
- **`leadpan: command not found`** depois de instalar: o mesmo `pipx ensurepath`.

---

## English

## Install

Leadpan needs **Python 3.10 or newer**. The easiest way is `pipx`, which installs the program in isolation and creates the `leadpan` command.

**1. Install `pipx` (once):**

- Linux (Debian/Ubuntu): `sudo apt install pipx && pipx ensurepath`
- macOS: `brew install pipx && pipx ensurepath`
- Windows: `py -m pip install --user pipx`, then `py -m pipx ensurepath`

Close and reopen the terminal. Other systems: <https://pipx.pypa.io/stable/installation/>.

**2. Install Leadpan:**

```bash
pipx install git+https://github.com/lenincsantiago/leadpan
```

**3. Open it:**

```bash
leadpan
```

Your browser opens at `http://127.0.0.1:8765`. To stop, press `Ctrl+C` in the terminal.

`pip install git+https://github.com/lenincsantiago/leadpan` works too (preferably inside a virtual environment).

## Update and uninstall

```bash
pipx upgrade leadpan
pipx uninstall leadpan
```

Updating and uninstalling **do not delete your data** (see below). `leadpan --version` shows the installed version.

## Where your data lives

| System | Folder |
|---|---|
| Linux | `~/.local/share/leadpan` (or `$XDG_DATA_HOME/leadpan`, if set) |
| macOS | `~/Library/Application Support/Leadpan` |
| Windows | `%APPDATA%\Leadpan` |

Inside: `leadpan.db` (the database) and `backups/` (one copy per day of use, the last 7). Leadpan prints the folder in use when it starts (`Dados em: ...`). To erase everything for good, close Leadpan and delete that folder.

Command options: `--data-dir DIR` uses another data folder; `--port N` changes the port (default 8765); `--no-browser` does not open the browser.

Running **from source** (`git clone` + `python3 -m leadpan`), the data lives in `data/` next to the code.

## Common problems

- **"Nao consegui usar a porta 8765" (port in use):** another program (or another open Leadpan) holds the port. Close it or use `--port 8766`.
- **`pipx: command not found`:** run `pipx ensurepath`, then close and reopen the terminal.
- **Python version error:** check with `python3 --version`; it must be 3.10 or newer.
- **`leadpan: command not found`** after installing: the same `pipx ensurepath`.
