# Ingestion script - course_mapping
# Kommentarer: Svenska
# Kod: Engelska


# Nyckel: exakt samma foldernamn på disk
# Värde: Kort course_tag blir en rad i courses som följer med varje chunk som metadata i ChromaDB
REPO_TO_COURSE_TAG: dict[str, str] = {
    "AI_engineering_course": "ai_engineering",
    "AI_engineering_four_weeks_course": "ai_engineering_4wk",
    "AI_ops": "ai_ops",
    "ai_intro_course_two_weeks": "ai_intro_2wk",
    "cloud_databricks_azure_course": "cloud_databricks_azure",
    "data_modeling_course": "data_modeling",
    "data_platform_course": "data_platform",
    "data_visualisation_bi_course": "data_viz_bi",
    "data_warehouse_course": "data_warehouse",
    "data_engineering_course": "data_engineering",
    "duckdb_sql_analytics_course": "sql_analytics",
    "linux_fundamentals_course": "linux_fundamentals",
    "llmops_course": "llmops",
    "programmering_inom_dataplatform_development": "data_platform_development",
    "python_course": "python",
}

# Suffix som avslutar varje spegelmapp under COMPLETE_COURSE_TRANSCRIPTS/ foldern
MIRROR_FOLDER_SUFFIX = "_DONE"


# Funktion för att skapa mina course_tags för varje repo
def get_course_tag(repo_name: str) -> str:
    """
    Looks up the course_tag for a repo name.

    Throws a clear error if repo_name is missing. NOT a silent fallback.
    A new or renamed repo should force a deliberate decision (adding
    a line here), rather than slipping through with the wrong tag.
    """
    try:
        return REPO_TO_COURSE_TAG[repo_name]
    except KeyError:
        raise KeyError(
            f"Unknown repo '{repo_name}' - Add it to REPO_TO_COURSE_TAG in course_mapping.py before ingestion can continue"
        ) from None


# Funktion för spegelmapparna, folder namnet ÄR REPO-NAMNET + "_DONE"
def get_mirror_course_tag(folder_name: str) -> str:
    """
    Looks up the course_tag for its mirror folder under COMPLETE_COURSE_TRANSCRIPTS/ folder.

    Each of the mirrored folder is named EXACTLY like a key in REPO_TO_COURSE_TAG
    plus the suffix "_DONE". Stripping the suffix lets get_course_tag() function do the lookup:
    Zero new mapping lines and an unknown folder still raises the same loud KeyError as an unknown repo.
    """
    # removesuffix() tar enbart bort "_DONE" om det står SIST i namnet.
    repo_name = folder_name.removesuffix(MIRROR_FOLDER_SUFFIX)
    # Samma explicita tabell för alla vanliga repon, samma fail fast, fail loud tänk vid okänt namn
    return get_course_tag(repo_name)
