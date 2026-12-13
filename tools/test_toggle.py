import tkinter as tk

root = tk.Tk()
root.title("Toggle Test")
root.geometry("300x200")
root.configure(bg="#f3f3f3")

CARD = "#ffffff"
FONT = "Segoe UI"

# Checkbox
relock_on = tk.BooleanVar(value=True)
frame_container = tk.Frame(root, bg=CARD)
frame_container.pack(fill=tk.X, padx=10, pady=10)

# Time setting frame (initially inside container)
time_frame = tk.Frame(frame_container, bg=CARD)
tk.Label(time_frame, text="解锁后", font=(FONT, 10), bg=CARD).pack(side=tk.LEFT)
tk.Spinbox(time_frame, from_=10, to=600, font=(FONT, 10), width=6).pack(side=tk.LEFT, padx=8)
tk.Label(time_frame, text="秒自动重新遮盖", font=(FONT, 10), bg=CARD).pack(side=tk.LEFT)

def toggle():
    if relock_on.get():
        time_frame.pack(fill=tk.X, pady=(4, 0))
        print("SHOW time_frame")
    else:
        time_frame.pack_forget()
        print("HIDE time_frame")

tk.Checkbutton(frame_container, text="解锁后自动重新遮盖", variable=relock_on,
               command=toggle, font=(FONT, 10), bg=CARD).pack(anchor="w")

toggle()  # initial state

root.mainloop()
