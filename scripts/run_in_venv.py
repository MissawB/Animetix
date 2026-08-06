import os
import subprocess
import sys


def main():
    args = sys.argv[1:]
    cwd = None
    venv_name = ".venv"

    # `--cwd` et `--venv` sont optionnels et acceptés dans n'importe quel ordre,
    # tant qu'ils précèdent la commande à lancer. `--venv` existe parce que tout
    # l'outillage ne vit pas dans le même environnement : black et mypy exigent
    # `pathspec>=1.0` là où les locks du projet épinglent 0.12.1, ils ne peuvent
    # donc PAS tourner depuis `.venv` (cf. docs/COMMANDS.md §6).
    while args and args[0] in ("--cwd", "--venv"):
        flag, args = args[0], args[1:]
        if not args:
            print(f"Error: {flag} requires an argument", file=sys.stderr)
            sys.exit(1)
        if flag == "--cwd":
            cwd = args[0]
        else:
            venv_name = args[0]
        args = args[1:]

    # Resolve cwd to an absolute path relative to repository root
    script_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(script_dir)
    if cwd:
        cwd = os.path.abspath(os.path.join(repo_root, cwd))

    # Detect the correct virtualenv python relative to repository root
    venv_dir = os.path.join(repo_root, venv_name)
    if not os.path.exists(venv_dir):
        print(f"Error: Virtual environment not found at {venv_dir}", file=sys.stderr)
        if venv_name != ".venv":
            # Sans ce message, un clone neuf voit un hook qui échoue sans dire
            # quoi créer — et la tentation est alors de le désactiver.
            print(
                f"Hint: {venv_name} is the lint/type toolchain, kept out of .venv "
                "on purpose. Create it with the command in docs/COMMANDS.md, "
                "section 'Python lint & type gate'.",
                file=sys.stderr,
            )
        sys.exit(1)

    venv_bin = "Scripts" if os.name == "nt" else "bin"
    python_exe = os.path.join(venv_dir, venv_bin, "python")
    if os.name == "nt" and not python_exe.endswith(".exe"):
        python_exe += ".exe"

    if not os.path.exists(python_exe):
        print(f"Error: Python executable not found at {python_exe}", file=sys.stderr)
        sys.exit(1)

    # Execute the command passed as arguments
    cmd_args = [python_exe] + args
    res = subprocess.run(cmd_args, cwd=cwd)
    sys.exit(res.returncode)


if __name__ == "__main__":
    main()
