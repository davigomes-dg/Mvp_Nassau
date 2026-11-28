# Projeto MVP — Notaê

Aplicação com front-end estático, uma API Flask para contas e perfis, SQLite para persistência e uma API FastAPI para cursos e simulação de notas do ENEM. O catálogo reúne instituições de Sergipe; as notas de corte são referências e não garantem aprovação.

## Estrutura

```text
Projeto-Mvp/
├── api/
│   └── courses.py          # API FastAPI de cursos e simulação
├── backend/
│   ├── app.py              # aplicação Flask
│   ├── database.py         # inicialização e conexão SQLite
│   ├── errors.py           # respostas de erro da API
│   ├── routes/             # rotas Flask de saúde, conta e perfil
│   └── services/           # autenticação e regras de perfil
├── data/
│   ├── schema.sql          # esquema unificado
│   └── cursos_ies_seed.sql # catálogo de cursos de referência
├── frontend/
│   ├── assets/             # CSS e JavaScript
│   ├── services/api.js     # chamadas às APIs
│   └── index.html
├── legacy/                 # banco e SQL originais, preservados como cópia
├── scripts/
│   └── merge_legacy_database.py # migração repetível com backup
├── dev.py                  # inicia as APIs e o servidor do front-end
├── requirements.txt
└── .gitignore
```

O banco ativo fica em `data/database.db`. Ele contém contas, perfis, alunos legados e o catálogo de cursos. A tabela `alunos` preserva a nota única antiga sem convertê-la artificialmente nas cinco notas do perfil atual. No projeto local, `legacy/Notae.db` e `legacy/banco_Notae.sql` permanecem como cópias de origem; a migração também guarda uma cópia do banco ativo anterior em `data/backups/`. O ZIP para download leva o banco unificado e omite essas cópias.

O catálogo inclui cursos com e sem pesos. A lista completa aparece em `/cursos`; a simulação ponderada de cinco notas só calcula resultados para cursos com pesos cadastrados.

Para repetir a importação no projeto local, execute `python scripts/merge_legacy_database.py`. O script faz uma cópia do banco ativo antes de importar e pode ser executado novamente sem duplicar os registros.

## Executar localmente

Requer Python 3.10 ou superior. Na raiz do projeto, crie e ative o ambiente virtual e instale as dependências:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Inicie os três serviços juntos:

```powershell
python dev.py
```

O front-end fica em <http://127.0.0.1:5500>, a API Flask na porta 5000 e a API FastAPI na porta 8000. O `dev.py` também reúne os logs dos serviços no terminal; pressione Ctrl+C para encerrá-los.

Para abrir a documentação interativa da FastAPI, acesse <http://127.0.0.1:8000/docs>.

## APIs

### Flask — contas e perfil

| Método | Rota | Acesso | Função |
|---|---|---|---|
| GET | `/api/health` | Público | Verifica a API |
| POST | `/api/auth/register` | Público | Cria usuário e sessão |
| POST | `/api/auth/login` | Público | Autentica e inicia sessão |
| POST | `/api/auth/logout` | Bearer | Revoga a sessão |
| GET | `/api/auth/me` | Bearer | Consulta o usuário autenticado |
| GET | `/api/profile` | Bearer | Consulta notas e localização |
| PUT | `/api/profile` | Bearer | Salva ou atualiza o perfil |

As rotas protegidas recebem `Authorization: Bearer <access_token>`. As senhas e os hashes dos tokens são armazenados no SQLite.

### FastAPI — cursos e simulação

| Método | Rota | Função |
|---|---|---|
| GET | `/` | Informa a quantidade de cursos e instituições |
| GET | `/cursos` | Lista cursos; aceita filtros opcionais `turno` e `cidade` |
| GET | `/cursos/{curso_id}` | Consulta um curso |
| POST | `/simular` | Calcula médias ponderadas e compara com notas de corte |

`/cursos` retorna instituição, curso, cidade, estado e nota de corte de referência. Os cursos antigos não têm pesos ENEM registrados; por isso, são listados para comparação, mas não entram na simulação ponderada atual.
