import sys, os, traceback
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, 'D:\\BLACK_AI_DEV_TEAM_AGENT')

try:
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QFont
    from app.ui.main_window import MainWindow
    from app.ui.style import STYLE
    
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setFont(QFont('Segoe UI', 10))
    app.setStyleSheet(STYLE)
    
    window = MainWindow()
    window.show()
    
    # Write to file since Qt swallows stdout
    with open('D:\\BLACK_AI_DEV_TEAM_AGENT\\debug_output.txt', 'w', encoding='utf-8') as f:
        f.write(f'Title: {window.windowTitle()}\n')
        f.write(f'Geometry: {window.geometry()}\n')
        f.write(f'Visible: {window.isVisible()}\n')
        f.write(f'Pages: {list(window.pages.keys())}\n')
        f.write(f'Stack count: {window.stack.count()}\n')
        f.write(f'Sidebar visible: {window.sidebar.isVisible()}\n')
        f.write(f'Sidebar children: {len(window.sidebar.children())}\n')
        for i in range(window.stack.count()):
            w = window.stack.widget(i)
            wname = type(w).__name__ if w else 'None'
            f.write(f'Widget {i}: {wname}\n')
        
        # Check central widget
        central = window.centralWidget()
        cname = type(central).__name__ if central else 'None'
        f.write(f'Central widget: {cname}\n')
        if central:
            f.write(f'Central children: {len(central.children())}\n')
            
        # Check main layout
        main_layout = central.layout() if central else None
        if main_layout:
            lname = type(main_layout).__name__
            f.write(f'Main layout type: {lname}\n')
            f.write(f'Main layout items: {main_layout.count()}\n')
            for i in range(main_layout.count()):
                item = main_layout.itemAt(i)
                if item:
                    w = item.widget()
                    if w:
                        wname = type(w).__name__
                        vis = w.isVisible()
                        w_val = w.width()
                        h_val = w.height()
                        f.write(f'  Layout item {i}: {wname}, visible={vis}, {w_val}x{h_val}\n')
                    else:
                        f.write(f'  Layout item {i}: spacer\n')
        
        f.write('DEBUG COMPLETE\n')
    
    print('Debug output written to debug_output.txt')
    sys.exit(0)
except Exception as e:
    with open('D:\\BLACK_AI_DEV_TEAM_AGENT\\debug_error.txt', 'w', encoding='utf-8') as f:
        f.write(traceback.format_exc())
    print(f'Error: {e}')
    sys.exit(1)
