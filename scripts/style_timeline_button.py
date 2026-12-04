"""Run in TouchDesigner to style the top timeline toggle as a native panel icon."""


def style_timeline_button(button):
    # Match the compact transport buttons; retain the existing click DAT.
    source = button.parent().op('open_effects_folder')
    button.par.w = 36
    if source is not None:
        button.par.x = int(source.par.x.eval()) - 8 - 36
    button.par.top = ''
    old = button.op('timeline_icon')
    if old is not None:
        old.destroy()
    icon = button.create('containerCOMP', 'timeline_icon')
    icon.par.w = 24
    icon.par.h = 18
    icon.par.x.expr = '(parent().width - me.width) / 2'
    icon.par.y.expr = '(parent().height - me.height) / 2'
    icon.par.bgalpha = 0
    icon.par.clickthrough = True
    label = button.op('label_text')
    grey = tuple(float(getattr(label.par, name).eval()) for name in
                 ('fontcolorr', 'fontcolorg', 'fontcolorb')) if label is not None else (.701961,) * 3
    # Three thin, staggered lines form the timeline icon.
    for name, x, y, w, h, color in (
        ('line_top', 3, 13, 12, 2, grey),
        ('line_middle', 8, 8, 12, 2, grey),
        ('line_bottom', 5, 3, 12, 2, grey),
    ):
        block = icon.create('containerCOMP', name)
        block.par.x, block.par.y = x, y
        block.par.w, block.par.h = w, h
        block.par.bgcolorr, block.par.bgcolorg, block.par.bgcolorb = color
        block.par.bgalpha = 1
        block.par.clickthrough = True
    return button


def apply():
    import inspect
    import ast
    from td import op
    timeline = op('/project1/performance_mode/timeline')
    button = op('/project1/performance_mode/ui/scene_bar/open_timeline')
    style_timeline_button(button)
    installer = timeline.op('install')
    call_marker = '\t# bottom strip'
    text = installer.text
    existing = next((n for n in ast.parse(text).body
                     if isinstance(n, ast.FunctionDef) and n.name == 'style_timeline_button'), None)
    if existing is not None:
        lines = text.splitlines(keepends=True)
        lines[existing.lineno - 1:existing.end_lineno] = [inspect.getsource(style_timeline_button)]
        installer.text = ''.join(lines)
    if '\tstyle_timeline_button(tb)' not in installer.text:
        # Keep the helper inside the portable timeline component so rebuilding
        # its UI never restores the old text button.
        installer.text = (inspect.getsource(style_timeline_button) + '\n\n' +
                          installer.text.replace(call_marker,
                              '\tstyle_timeline_button(tb)\n' + call_marker, 1))
    return button


if __name__ == '__main__':
    apply()
