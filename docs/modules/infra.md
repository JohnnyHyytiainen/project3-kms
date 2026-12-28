# Infrastructure

The Azure stack of the KMS, described with Terraform in `infra/`, and the deployment from `main` in `.github/workflows/cd.yml`. The page, the API and ChromaDB run as three Container Apps in one environment, and Postgres as a managed server. The whole stack is built and torn down from the repository.

```
browser
   |  HTTPS
   v
ca-kms-frontend  --HTTPS, X-API-Key-->  ca-kms-api  --HTTPS-->  Grunden.ai, Logfire
Streamlit                               FastAPI
                                           |
                                           +--HTTP, inside the environment-->  ca-kms-chroma  -->  Azure Files
                                           |                                   ChromaDB            share chroma-data
                                           |
                                           +--port 5432-->  psql-kms-<suffix>-<region>
                                                            PostgreSQL 18, database kms_db
```

## Files

| File | Contents |
|---|---|
| `infra/providers.tf` | The providers `azurerm` and `azapi`. The exact versions are locked in `.terraform.lock.hcl` |
| `infra/variables.tf` | Every variable. The personal ones have no default, so `plan` stops when one is missing |
| `infra/terraform.tfvars.example` | Template for `terraform.tfvars`, which holds the personal values and is gitignored |
| `infra/registry.tf` | The resource group `rg-kms`, the container registry, and the identity the apps use to pull images from it |
| `infra/images.tf` | Builds and pushes both images from the computer that runs Terraform. Docker has to be running |
| `infra/frontend.tf` | The Container Apps environment `cae-kms`, and the page |
| `infra/api.tf` | The API with its secrets, its settings and its probes against `/health` |
| `infra/chroma.tf` | ChromaDB, with the file share mounted on `/data` |
| `infra/storage.tf` | The storage account, the file share, and the link that makes the share available in the environment |
| `infra/database.tf` | The Postgres server, the database `kms_db`, and the firewall rule for services in Azure |
| `infra/github.tf` | The identity GitHub Actions logs in with, its trust in this repository, and its role |
| `infra/budget.tf` | A monthly budget for the subscription, with two alerts |
| `infra/outputs.tf` | `frontend_url`, the address of the page |
| `.github/workflows/cd.yml` | Runs CI on a push to `main`, then builds and deploys both images |

## The three apps

| App | Image | Reached from | Replicas |
|---|---|---|---|
| `ca-kms-frontend` | `frontend/Dockerfile` | The internet, over HTTPS | One, always running |
| `ca-kms-api` | `Dockerfile` | The internet, over HTTPS | One, always running |
| `ca-kms-chroma` | `chromadb/chroma:1.5.9`, the same as in `docker-compose.yml` | Apps in the environment, as `http://ca-kms-chroma` | One, always running |

Each app has half a CPU core and 1 GiB of memory.

## Settings and secrets

`terraform.tfvars` holds the subscription, a suffix that makes the names unique in Azure, and `app_env`, a map with the same names as in `.env`.

| Value | Where it ends up |
|---|---|
| `KMS_API_KEY` | A secret in the API and in the page |
| `DB_PASSWORD` | The password of the Postgres server, and a secret in the API |
| `GRUNDEN_API_KEY`, `ANSWER_API_KEY`, `LOGFIRE_TOKEN` | Secrets in the API |
| `ANSWER_BASE_URL`, `ANSWER_MODEL` | Plain environment variables in the API |
| The addresses of Postgres, ChromaDB and the API | Read from the resources by Terraform |

The images hold no settings. `terraform.tfvars` and the state file contain the secrets in plain text, and both are gitignored.

## Building the stack, in order

```
1. The budget, the resource group and the Postgres server, on their own
2. The rest of the stack, in the same region
3. The index for ChromaDB, to the file share          the API is up when the collection exists
4. The dump of Postgres, to kms_db
5. The reconciliation, run inside the API container   Reconciliation is OK
6. AZURE_CLIENT_ID and DEPLOY_ENABLED on GitHub
```

The server comes first because its size is not always available in a region. A refusal then costs an empty resource group, and the region can be changed with `location` and `postgres_location` in `terraform.tfvars`. The commands are in [commands.md](../commands.md#10-deployment).

## One push to `main`, in order

```
push to main, a merged pull request
  -> ci: the whole ci.yml, ruff and both test suites
  -> deploy: runs when DEPLOY_ENABLED is "true"
       -> GitHub's token is exchanged for temporary access to Azure (OIDC)
       -> both images are built and pushed, tagged with the commit's SHA
       -> the API gets its new image, then the page
```

| On GitHub | Kind | Value |
|---|---|---|
| `AZURE_CLIENT_ID` | Secret | The client id of `id-kms-github`. New every time the stack is built |
| `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` | Secrets | Belong to the Azure account and stay the same |
| `ACR_NAME` | Variable | The name of the registry |
| `DEPLOY_ENABLED` | Variable | `true` when the stack is up, `false` when it is torn down |

## Monitoring

- **Probes.** Azure calls `/health` on the API every ten seconds. Three missed answers in a row restart the container, and a new version gets traffic when `/health` answers.
- **Logfire.** The API sends its traces to the same project as a local run. `/health` is excluded.
- **Budget.** The owner of the subscription gets a mail when half of the monthly amount is spent, and when the forecast for the month reaches all of it. A budget sends mail and stops nothing. The amount is in the currency of the account.

## Decisions worth knowing

- **Postgres is a managed service.** Azure runs the engine and owns the disk. Postgres needs to own its data folder with strict permissions, which a mounted file share does not allow, so a container was ruled out.
- **ChromaDB is a container with a file share.** The disk of a container disappears with it, and the share stays. The mount option `nobrl` keeps the locks of the SQLite file inside the container, and one replica means one process writes to it.
- **The index is built locally and moved.** The course material exists on one computer. Postgres moves as a dump, and ChromaDB as `chroma.sqlite3` together with the folder of the vector segment in use. The newest vectors wait in the SQLite file until ChromaDB writes them to the folder, so both come from the same copy.
- **The stack lives in one region.** The page, the API and the databases call each other for every question. `postgres_location` exists for the days when a region has no room for the server, and the region is part of the server's name.
- **The environment is created with `azapi`.** It needs the mode `WorkloadProfiles`, which supports Azure Files and apps that call each other by name. `azurerm` 5.16 has no argument for the mode.
- **Terraform creates the apps, and CD owns their images.** `ignore_changes` on the image keeps `terraform plan` empty after a deployment.
- **Values that belong to a resource are references.** The address of the API or the database follows along when the resource is built again.
- **GitHub logs in with OIDC.** Azure trusts tokens from this repository and the branch `main`, so there is no password to store or renew.
- **The API is public and takes HTTPS.** Anyone can see on `/health` that it is up. The other endpoints need the key, which travels in a header.

## Known limitations

- **The size of the Postgres server can be refused.** `B_Standard_B1ms` is part of the free amount for students, and a region can be out of capacity for hours. The same command can work later, or in another region.
- **The state file is local.** One person runs Terraform, from one computer.
- **The Postgres firewall lets in every service in Azure.** The password protects the database. A private network needs an environment with a virtual network of its own.
- **The identity for CD can do more than it needs.** It is Contributor on `rg-kms`, which includes reading the secrets of the apps.
- **Nobody gets a mail when the service is down.** The probes restart the API, and an outage shows on the page and in Logfire.
- **The first `apply` can need a second run.** A new registry does not always answer when the images are pushed.
- **The addresses are new after every build.** `terraform output frontend_url` prints the address of the page.
- **New course material is moved by hand.** The index is rebuilt locally, and steps 3 to 5 are run again.
