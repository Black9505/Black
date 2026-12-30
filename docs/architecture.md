# BLACK AI DEV TEAM — Architecture Diagrams

## System Architecture

```mermaid
graph TB
    subgraph "Desktop Application"
        UI[MainWindow<br/>PySide6 Qt]
        Pages[Page Widgets<br/>Team/Settings/Build/etc]
    end
    
    subgraph "Core Services"
        CS[ChatService]
        PS[ProjectService]
        MS[ModelManager]
        GM[GitManager]
        CA[CoverageAnalyzer]
        AR[AutoRepairManager]
    end
    
    subgraph "Workers"
        OW[OllamaWorker]
        TW[TeamWorker]
        EW[EXEBuilderWorker]
        TRW[TestRunnerWorker]
        RPW[RepairWorker]
    end
    
    subgraph "Configuration"
        AS[AppSettings<br/>JSON Store]
        LC[LanguageManager<br/>i18n]
        OC[OllamaConfig<br/>JSON]
    end
    
    subgraph "External"
        Ollama[Ollama API<br/>Local/Remote]
        Git[Git CLI]
        Python[Python Interpreter]
    end
    
    UI --> Pages
    UI --> CS
    UI --> PS
    Pages --> CS
    Pages --> MS
    CS --> OW
    PS --> TRW
    PS --> RPW
    PS --> EW
    OW --> Ollama
    GM --> Git
    TRW --> Python
    AR --> PS
    AS --> LC
    OC --> Ollama
```

## Module Dependencies

```mermaid
graph LR
    subgraph "UI Layer"
        MW[main_window.py]
        SP[settings_page.py]
        BP[build_page.py]
        TP[team_page.py]
        DP[diagnostics_page.py]
    end
    
    subgraph "Core Layer"
        CS[chat_service.py]
        PS[project_service.py]
        MS[model_manager.py]
        GM[git_manager.py]
        SM[sandbox_manifest.py]
        SS[sandbox_staging.py]
        WS[windows_sandbox.py]
    end
    
    subgraph "Config Layer"
        AS[app_settings.py]
        LC[language_manager.py]
        OC[ollama_config.py]
        PU[_path_utils.py]
        CF[config.py]
    end
    
    subgraph "Workers Layer"
        OW[ollama.py]
        TW[team.py]
        EW[exe_builder.py]
        TRW[test_runner.py]
        RPW[repair.py]
    end
    
    MW --> CS
    MW --> PS
    MW --> MS
    SP --> AS
    SP --> LC
    BP --> PS
    TP --> TW
    DP --> OC
    CS --> OC
    PS --> GM
    PS --> WS
    PS --> SS
    PS --> SM
    WS --> PU
    SS --> PU
    OW --> OC
    TRW --> PU
```

## Data Flow — Chat

```mermaid
sequenceDiagram
    participant User
    participant UI as MainWindow
    participant CS as ChatService
    participant CSM as ChatSessionManager
    participant OW as OllamaWorker
    participant Ollama as Ollama API
    
    User->>UI: Enter message
    UI->>CS: send_message(text)
    CS->>CSM: save_session(message)
    CS->>OW: chat(model, messages)
    OW->>Ollama: POST /api/chat
    Ollama-->>OW: response
    OW-->>CS: result
    CS-->>UI: display response
    UI-->>User: Show answer
```

## Data Flow — Project Build

```mermaid
sequenceDiagram
    participant User
    participant UI as MainWindow
    participant PS as ProjectService
    participant EW as EXEBuilderWorker
    participant PyInstaller as PyInstaller
    participant FS as File System
    
    User->>UI: Click Build
    UI->>PS: build_project(name)
    PS->>EW: start_build(project_root)
    EW->>PyInstaller: pyinstaller --onefile
    PyInstaller-->>EW: dist/app.exe
    EW->>FS: copy to dist/
    EW-->>PS: result
    PS-->>UI: success
    UI-->>User: Show success
```

## Configuration Hierarchy

```mermaid
graph TB
    subgraph "Settings Storage"
        AS[app_settings.json<br/>Unified Store]
        OC[ollama.json<br/>Ollama Config]
        LC[language.json<br/>Language State]
    end
    
    subgraph "Default Values"
        DS[DEFAULT_SETTINGS<br/>app_settings.py]
        DC[DEFAULT_CONFIG<br/>ollama_config.py]
    end
    
    subgraph "Runtime"
        QSL[QSettingsLike<br/>Compatibility Layer]
        LM[LanguageManager]
    end
    
    AS --> DS
    OC --> DC
    QSL --> AS
    LM --> LC
    LM --> AS
```

## Key Classes

```mermaid
classDiagram
    class MainWindow {
        +QStackedWidget stack
        +LanguageManager language_manager
        +ChatService chat_service
        +ProjectService project_service
        +open_page(name)
        +send_message()
        +retranslate_ui()
    }
    
    class ChatService {
        +ChatSessionManager session_manager
        +LanguageManager language_manager
        +send_message(text) dict
        +save_session(name) dict
        +load_session(name) dict
    }
    
    class ProjectService {
        +ProjectBuilder builder
        +TestRunner test_runner
        +AutoRepairManager repair_manager
        +create_project(name, files) dict
        +start_project_tests(name) dict
        +prepare_repair(name) dict
    }
    
    class OllamaClient {
        +Session _session
        +str base_url
        +bool verify_ssl
        +chat(model, messages) dict
        +tags() dict
    }
    
    class AppSettings {
        +dict DEFAULT_SETTINGS
        +load_settings() dict
        +save_settings(data) None
        +get_setting(key) Any
        +set_setting(key, value) None
    }
    
    MainWindow --> ChatService
    MainWindow --> ProjectService
    ChatService --> OllamaClient
    ProjectService --> AppSettings
```
