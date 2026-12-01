; STL Navigator — instalador do Windows (Inno Setup 6). Gerado por construir-instalador.ps1, que passa:
;   /DVersao=X.Y.Z  /DFonte=<pasta montada: python\ embutido + stlnavigator\ + EMPACOTADO>  /DSaida=<pasta do .exe>
; Instala por usuário (sem administrador) em %LOCALAPPDATA%\Programs\STL Navigator; configuração em %APPDATA%\STL Navigator.

#ifndef Versao
  #define Versao "0.0.0"
#endif

[Setup]
AppId={{8C1B2F3A-5D4E-4B7A-9E21-3F6A0C9D7B51}
AppName=STL Navigator
AppVersion={#Versao}
AppVerName=STL Navigator {#Versao}
AppPublisher=STL Navigator
AppPublisherURL=https://github.com/luizhomero/STLNavigatorReleases
AppSupportURL=https://github.com/luizhomero/STLNavigatorReleases/issues
DefaultDirName={localappdata}\Programs\STL Navigator
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Saida}
OutputBaseFilename=STL-Navigator-Setup-{#Versao}
SetupIconFile={#Fonte}\stlnavigator\icone.ico
UninstallDisplayIcon={app}\stlnavigator\icone.ico
UninstallDisplayName=STL Navigator
LicenseFile={#Fonte}\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na Área de Trabalho"; GroupDescription: "Atalhos:"
Name: "iniciar"; Description: "Iniciar o STL Navigator (em segundo plano) quando ligar o computador"; GroupDescription: "Início automático:"; Flags: unchecked

[InstallDelete]
; versão anterior: caches de Python antigos
Type: filesandordirs; Name: "{app}\stlnavigator\__pycache__"

[Files]
Source: "{#Fonte}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\STL Navigator"; Filename: "{app}\python\pythonw.exe"; Parameters: "-I -X utf8 ""{app}\stlnavigator\servidor.py"""; WorkingDir: "{app}\stlnavigator"; IconFilename: "{app}\stlnavigator\icone.ico"; Comment: "Abre o STL Navigator no navegador"
Name: "{userprograms}\Desinstalar STL Navigator"; Filename: "{uninstallexe}"
Name: "{userdesktop}\STL Navigator"; Filename: "{app}\python\pythonw.exe"; Parameters: "-I -X utf8 ""{app}\stlnavigator\servidor.py"""; WorkingDir: "{app}\stlnavigator"; IconFilename: "{app}\stlnavigator\icone.ico"; Tasks: desktopicon
Name: "{userstartup}\STL Navigator"; Filename: "{app}\python\pythonw.exe"; Parameters: "-I -X utf8 ""{app}\stlnavigator\servidor.py"" --sem-abrir"; WorkingDir: "{app}\stlnavigator"; IconFilename: "{app}\stlnavigator\icone.ico"; Tasks: iniciar

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-I -X utf8 ""{app}\stlnavigator\servidor.py"""; WorkingDir: "{app}\stlnavigator"; Description: "Abrir o STL Navigator agora"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; a pasta é sempre a padrão (DisableDirPage): inclui arquivos que o botão "Atualizar" trouxe depois
Type: filesandordirs; Name: "{app}"

[Code]
procedure RodarAjuda(Dir, Args: String);
var
  Rc: Integer;
begin
  if FileExists(Dir + '\python\python.exe') and FileExists(Dir + '\stlnavigator\desinstalar_ajuda.py') then
    if not Exec(Dir + '\python\python.exe', '-I -X utf8 "' + Dir + '\stlnavigator\desinstalar_ajuda.py" ' + Args,
                Dir + '\stlnavigator', SW_HIDE, ewWaitUntilTerminated, Rc) then
      Log('desinstalar_ajuda nao rodou');
end;

{ atualização por cima: fecha o servidor da versão instalada (o Python embutido não pode ser trocado em uso) }
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  RodarAjuda(WizardDirValue, '--parar');
  Result := '';
end;

function InitializeUninstall(): Boolean;
var
  Args: String;
begin
  Args := '--parar';
  if not UninstallSilent then
  begin
    if MsgBox('Remover também a CONFIGURAÇÃO e os DADOS GERADOS na biblioteca?' + #13#10 + #13#10 +
              'Dados gerados: lista de modelos, miniaturas e os resultados do fatiamento (refazer o fatiamento leva horas).' + #13#10 +
              'Escolha "Sim" para testar a instalação do zero.' + #13#10 + #13#10 +
              'Seus modelos originais e a pasta _meus_dados (avaliações, vendas, custos) NÃO são apagados.',
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      Args := Args + ' --config --gerados';
      if MsgBox('Apagar também os modelos IMPORTADOS (pasta Pessoais da biblioteca)?' + #13#10 +
                'São cópias: os originais (ex.: em Downloads) continuam onde estão.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        Args := Args + ' --pessoais';
    end;
  end;
  RodarAjuda(ExpandConstant('{app}'), Args);
  Result := True;
end;
