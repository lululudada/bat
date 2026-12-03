import os
import re
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


INVALID_NAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
WINDOWS_DEVICES = re.compile(r"(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³])", re.IGNORECASE)


def natural_sort_key(filename):
    parts = re.split(r"([0-9]+)", filename.casefold())
    return [int(part) if index % 2 else part for index, part in enumerate(parts)], filename


def validate_filename(filename):
    device_name = filename.split(".", 1)[0].rstrip()
    if (
        not filename
        or filename.endswith((" ", "."))
        or INVALID_NAME_CHARS.search(filename)
        or WINDOWS_DEVICES.fullmatch(device_name)
    ):
        raise ValueError(f"生成的文件名无效：{filename}")


def list_files(folder):
    return [name for name in os.listdir(folder) if os.path.isfile(os.path.join(folder, name))]


def build_sequence_plan(folder, filenames, prefix, start_text):
    try:
        if not re.fullmatch(r"[0-9]+", start_text.strip()):
            raise ValueError
        start = int(start_text)
    except ValueError:
        raise ValueError("起始序号请输入大于或等于 0 的整数。") from None

    if INVALID_NAME_CHARS.search(prefix):
        raise ValueError("前缀包含文件名不支持的字符。")

    script_path = os.path.realpath(__file__)
    if os.path.normcase(os.path.realpath(folder)) == os.path.normcase(os.path.dirname(script_path)):
        launcher_names = {os.path.normcase(os.path.basename(script_path)), os.path.normcase("运行.cmd")}
        filenames = [name for name in filenames if os.path.normcase(name) not in launcher_names]

    plan = []
    for number, old in enumerate(sorted(filenames, key=natural_sort_key), start=start):
        extension = os.path.splitext(old)[1]
        new = f"{prefix}{number}{extension}"
        validate_filename(new)
        plan.append((old, new))

    return plan


def build_replace_plan(filenames, find_text, replacement, use_regex):
    plan = []
    for old in filenames:
        stem, extension = os.path.splitext(old)
        if use_regex:
            new = re.sub(find_text, replacement, stem) + extension
        else:
            new = stem.replace(find_text, replacement) + extension
        if new != old:
            validate_filename(new)
            plan.append((old, new))
    return plan


def check_sequence_targets(folder, changes):
    moving_names = {os.path.normcase(old) for old, _ in changes}
    for _, new in changes:
        if os.path.normcase(new) not in moving_names and os.path.lexists(os.path.join(folder, new)):
            raise FileExistsError(f"目标名称已被占用：{new}。请调整文件名前缀或起始序号。")


def move_to_free_path(source, destination):
    if os.path.lexists(destination):
        raise FileExistsError(f"目标路径已被占用：{destination}")
    os.rename(source, destination)


def apply_sequence(folder, changes):
    check_sequence_targets(folder, changes)
    staging_folder = tempfile.mkdtemp(prefix=".rename-", dir=folder)
    staged = []
    completed = []
    try:
        # 先移开原文件，目标名才能安全地使用本批次中的其他原文件名。
        for index, (old, new) in enumerate(changes):
            original = os.path.join(folder, old)
            temporary = os.path.join(staging_folder, str(index))
            destination = os.path.join(folder, new)
            os.rename(original, temporary)
            staged.append((original, temporary, destination))

        for original, temporary, destination in staged:
            move_to_free_path(temporary, destination)
            completed.append((original, temporary, destination))
    except OSError as error:
        recovery_errors = []
        still_at_destination = set()
        for original, temporary, destination in reversed(completed):
            try:
                move_to_free_path(destination, temporary)
            except OSError:
                still_at_destination.add(temporary)
                recovery_errors.append(f"{destination} → {original}")

        for original, temporary, _ in reversed(staged):
            if temporary not in still_at_destination:
                try:
                    move_to_free_path(temporary, original)
                except OSError:
                    recovery_errors.append(f"{temporary} → {original}")

        if recovery_errors:
            paths = "\n".join(recovery_errors)
            raise OSError(f"{error}\n\n以下文件需要手动恢复：\n{paths}") from error
        raise
    finally:
        try:
            os.rmdir(staging_folder)
        except OSError:
            # 目录中可能还有未能恢复的文件。
            pass


def main():
    root = tk.Tk()
    root.title("批量重命名工具（简洁版）")
    root.geometry("640x520")
    root.minsize(480, 400)

    folder_path = tk.StringVar()
    find_text = tk.StringVar()
    replacement = tk.StringVar()
    use_regex = tk.BooleanVar()
    prefix = tk.StringVar()
    start_text = tk.StringVar(value="1")
    status = tk.StringVar()

    def choose_folder():
        folder = filedialog.askdirectory()
        if folder:
            folder_path.set(folder)

    def show_plan(plan):
        file_list.delete(*file_list.get_children())
        for old, new in plan:
            file_list.insert("", "end", values=(old, new))

    def preview_results():
        folder = folder_path.get()
        if not folder:
            messagebox.showerror("错误", "请先选择文件夹。")
            return None
        folder = os.path.abspath(folder)
        numbering = modes.select() == str(sequence_tab)
        try:
            filenames = list_files(folder)
            if numbering:
                plan = build_sequence_plan(folder, filenames, prefix.get(), start_text.get())
            else:
                plan = build_replace_plan(filenames, find_text.get(), replacement.get(), use_regex.get())
            changes = [(old, new) for old, new in plan if old != new]
            if numbering:
                check_sequence_targets(folder, changes)
        except (OSError, ValueError, re.error) as error:
            show_plan([])
            status.set("")
            messagebox.showerror("无法生成预览", str(error))
            return None

        show_plan(plan)
        status.set(f"预计重命名 {len(changes)} 个文件")
        return folder, numbering, changes

    def rename_files():
        preview = preview_results()
        if preview is None:
            return
        folder, numbering, changes = preview
        if not changes:
            messagebox.showinfo("重命名", "当前没有需要重命名的文件。")
            return
        if numbering and not messagebox.askyesno(
            "确认顺序编号", f"按当前预览重命名 {len(changes)} 个文件？"
        ):
            return

        changed = 0
        try:
            if numbering:
                apply_sequence(folder, changes)
                changed = len(changes)
            else:
                for old, new in changes:
                    try:
                        move_to_free_path(os.path.join(folder, old), os.path.join(folder, new))
                    except FileExistsError:
                        continue
                    changed += 1
        except OSError as error:
            messagebox.showerror("重命名失败", str(error))
            return

        status.set(f"已重命名 {changed} 个文件")
        messagebox.showinfo("完成", f"重命名完成，共修改 {changed} 个文件。")

    folder_row = ttk.Frame(root, padding=10)
    folder_row.pack(fill="x")
    ttk.Label(folder_row, text="文件夹").pack(side="left")
    ttk.Entry(folder_row, textvariable=folder_path).pack(side="left", fill="x", expand=True, padx=8)
    ttk.Button(folder_row, text="选择文件夹", command=choose_folder).pack(side="left")

    modes = ttk.Notebook(root)
    modes.pack(fill="x", padx=10)
    replace_tab = ttk.Frame(modes, padding=10)
    sequence_tab = ttk.Frame(modes, padding=10)
    modes.add(replace_tab, text="查找替换")
    modes.add(sequence_tab, text="顺序编号")

    def add_field(tab, row, label, variable, width):
        ttk.Label(tab, text=label).grid(row=row, column=0, sticky="w", pady=3)
        ttk.Entry(tab, textvariable=variable, width=width).grid(row=row, column=1, sticky="w", padx=8)

    add_field(replace_tab, 0, "查找内容", find_text, 40)
    add_field(replace_tab, 1, "替换为", replacement, 40)
    ttk.Checkbutton(replace_tab, text="使用正则表达式", variable=use_regex).grid(row=2, columnspan=2, sticky="w")

    add_field(sequence_tab, 0, "文件名前缀", prefix, 30)
    add_field(sequence_tab, 1, "起始序号", start_text, 12)
    ttk.Label(sequence_tab, text="按文件名升序，数字按大小排列。").grid(row=2, columnspan=2, sticky="w")

    actions = ttk.Frame(root, padding=10)
    actions.pack(fill="x")
    ttk.Button(actions, text="预览结果", command=preview_results).pack(side="left")
    ttk.Button(actions, text="开始重命名", command=rename_files).pack(side="left", padx=8)
    ttk.Label(actions, textvariable=status).pack(side="right")

    preview_frame = ttk.Frame(root)
    preview_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))
    file_list = ttk.Treeview(preview_frame, columns=("old", "new"), show="headings")
    file_list.heading("old", text="原文件名")
    file_list.heading("new", text="新文件名")
    scrollbar = ttk.Scrollbar(preview_frame, orient="vertical", command=file_list.yview)
    file_list.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    file_list.pack(side="left", fill="both", expand=True)

    def clear_preview(*_):
        show_plan([])
        status.set("")

    for variable in (folder_path, find_text, replacement, use_regex, prefix, start_text):
        variable.trace_add("write", clear_preview)
    modes.bind("<<NotebookTabChanged>>", clear_preview)

    root.mainloop()


if __name__ == "__main__":
    main()
