# 02_spark_process.py - Spark Processing & Analysis
# Cleans, transforms, and aggregates job data using Spark.

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import ArrayType, StringType

# Configuration
MONGO_URI = "mongodb://localhost:27017/abd"
INPUT_COLLECTION = "jobs"
PROCESSED_COLLECTION = "jobs_processed"
AGG_PREFIX = "agg_"

# Skills to extract from job requirements
SKILL_KEYWORDS = [
    "python", "java", "javascript", "typescript", "php", "go", "golang",
    "ruby", "c\\+\\+", "c#", "swift", "kotlin", "rust", "scala",
    "sql", "mysql", "postgresql", "mongodb", "redis", "elasticsearch",
    "html", "css", "react", "angular", "vue", "next\\.js", "node\\.js",
    "nodejs", "express", "django", "flask", "spring", "laravel",
    "flutter", "docker", "kubernetes", "aws", "gcp", "azure",
    "git", "linux", "devops", "agile", "scrum",
    "machine learning", "deep learning", "tensorflow", "pytorch",
    "pandas", "spark", "hadoop", "kafka", "airflow",
    "tableau", "power bi", "figma",
    "rest api", "graphql", "microservices",
]

# Display names for skills (matching order above)
SKILL_DISPLAY = [
    "Python", "Java", "Javascript", "Typescript", "PHP", "Go", "Golang",
    "Ruby", "C++", "C#", "Swift", "Kotlin", "Rust", "Scala",
    "SQL", "MySQL", "PostgreSQL", "MongoDB", "Redis", "Elasticsearch",
    "HTML", "CSS", "React", "Angular", "Vue", "Next.js", "Node.js",
    "NodeJS", "Express", "Django", "Flask", "Spring", "Laravel",
    "Flutter", "Docker", "Kubernetes", "AWS", "GCP", "Azure",
    "Git", "Linux", "DevOps", "Agile", "Scrum",
    "Machine Learning", "Deep Learning", "TensorFlow", "PyTorch",
    "Pandas", "Spark", "Hadoop", "Kafka", "Airflow",
    "Tableau", "Power BI", "Figma",
    "REST API", "GraphQL", "Microservices",
]


def create_spark_session() -> SparkSession:
    # Create SparkSession with MongoDB connector.
    spark = (
        SparkSession.builder
        .appName("ABD-JobMarket-Analysis")
        .master("local[*]")
        .config("spark.mongodb.read.connection.uri", f"{MONGO_URI}.{INPUT_COLLECTION}")
        .config("spark.mongodb.write.connection.uri", f"{MONGO_URI}.{PROCESSED_COLLECTION}")
        .config(
            "spark.jars.packages",
            "org.mongodb.spark:mongo-spark-connector_2.12:10.4.1",
        )
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    return spark


def read_from_mongodb(spark: SparkSession):
    # Read the jobs collection from MongoDB into a Spark DataFrame.
    df = (
        spark.read
        .format("mongodb")
        .option("connection.uri", f"{MONGO_URI}")
        .option("database", "abd")
        .option("collection", INPUT_COLLECTION)
        .load()
    )
    print(f"Read {df.count()} documents from MongoDB.")
    df.printSchema()
    return df


def normalize_location_expr():
    city_mappings = [
        ("jakarta selatan", "Jakarta"),
        ("jakarta pusat", "Jakarta"),
        ("jakarta barat", "Jakarta"),
        ("jakarta timur", "Jakarta"),
        ("jakarta utara", "Jakarta"),
        ("dki jakarta", "Jakarta"),
        ("jakarta", "Jakarta"),
        ("bandung", "Bandung"),
        ("surabaya", "Surabaya"),
        ("yogyakarta", "Yogyakarta"),
        ("semarang", "Semarang"),
        ("medan", "Medan"),
        ("makassar", "Makassar"),
        ("denpasar", "Bali"),
        ("bali", "Bali"),
        ("tangerang", "Tangerang"),
        ("bekasi", "Bekasi"),
        ("bogor", "Bogor"),
        ("depok", "Depok"),
        ("malang", "Malang"),
        ("solo", "Solo"),
        ("remote", "Remote"),
    ]

    expr = F.when(F.lower(F.col("location")).contains("jakarta selatan"), F.lit("Jakarta"))
    for pattern, city in city_mappings[1:]:
        expr = expr.when(F.lower(F.col("location")).contains(pattern), F.lit(city))

    return expr.otherwise(
        F.trim(F.element_at(F.split(F.col("location"), ","), 1))
    )


def normalize_job_type_expr():
    # Build a Spark SQL CASE expression to normalize job types.
    jt_lower = F.lower(F.col("job_type"))
    return (
        F.when(jt_lower.contains("full"), F.lit("Full-time"))
        .when(jt_lower.contains("part"), F.lit("Part-time"))
        .when(jt_lower.contains("contract") | jt_lower.contains("kontrak"), F.lit("Contract"))
        .when(jt_lower.contains("intern") | jt_lower.contains("magang"), F.lit("Internship"))
        .when(jt_lower.contains("freelance"), F.lit("Freelance"))
        .otherwise(F.trim(F.col("job_type")))
    )


def categorize_experience_expr():
    # Build a Spark SQL CASE expression to categorize experience.
    exp_lower = F.lower(F.col("experience_level"))
    return (
        F.when(F.col("experience_level").isNull(), F.lit("Unknown"))
        .when(
            exp_lower.contains("fresh") | exp_lower.contains("entry") | exp_lower.contains("lulusan baru"),
            F.lit("Fresh Graduate"),
        )
        .when(exp_lower.contains("junior"), F.lit("Junior"))
        .when(exp_lower.contains("senior"), F.lit("Senior"))
        .when(exp_lower.contains("mid") | exp_lower.contains("menengah"), F.lit("Mid-Level"))
        .when(exp_lower.rlike("\\b[01]\\b"), F.lit("Fresh Graduate"))
        .when(exp_lower.rlike("\\b[23]\\b"), F.lit("Junior"))
        .when(exp_lower.rlike("\\b[456]\\b"), F.lit("Mid-Level"))
        .when(exp_lower.rlike("\\b[789]\\b|\\b\\d{2,}\\b"), F.lit("Senior"))
        .otherwise(F.lit("Unknown"))
    )


def parse_salary_expr(col_name: str, agg_func: str):
    # Parse Indonesian salary strings and extract min or max.
    col = F.col(col_name)
    # Remove 'Rp', 'per month', 'per year', etc.
    cleaned = F.regexp_replace(col, "(?i)(rp|per month|per year|/bulan|/tahun|per bulan)", "")
    # Replace dots that are thousand separators (3-digit groups after dot)
    # Indonesian: 5.500.000 -> 5500000
    cleaned = F.regexp_replace(cleaned, "(\\d)\\.(\\d{3})", "$1$2")
    cleaned = F.regexp_replace(cleaned, "(\\d)\\.(\\d{3})", "$1$2")  # Second pass for >1M
    cleaned = F.regexp_replace(cleaned, "(\\d)\\.(\\d{3})", "$1$2")  # Third pass

    if agg_func == "min":
        # Get first number
        num = F.regexp_extract(cleaned, "(\\d+)", 1)
    else:
        # Get the last number - use the whole string split approach
        # Extract all numbers, take the last one
        num = F.regexp_extract(cleaned, ".*?(\\d+)\\s*$", 1)

    return F.when(
        (col.isNotNull()) & (F.length(num) > 0) & (num.cast("double") > 100),
        num.cast("double"),
    ).otherwise(F.lit(None).cast("double"))


def extract_skills_expr():
    # Build a Spark SQL expression to extract skills as an array.
    # For each skill, check if it exists in the text and create an array
    req_lower = F.lower(F.coalesce(F.col("job_requirements"), F.lit("")))
    resp_lower = F.lower(F.coalesce(F.col("job_responsibilities"), F.lit("")))
    combined = F.concat(req_lower, F.lit(" "), resp_lower)

    skill_columns = []
    for pattern, display in zip(SKILL_KEYWORDS, SKILL_DISPLAY):
        skill_columns.append(
            F.when(combined.rlike(f"(?i)\\b{pattern}\\b"), F.lit(display))
        )

    # Filter nulls from the array
    return F.array_compact(F.array(*skill_columns))


def process_data(spark: SparkSession, df):
    print("Processing & Transforming Data...")

    processed = df.select(
        F.col("job_title"),
        F.col("company_name"),
        F.col("location").alias("location_raw"),
        normalize_location_expr().alias("location"),
        F.col("job_type").alias("job_type_raw"),
        normalize_job_type_expr().alias("job_type"),
        F.col("experience_level").alias("experience_level_raw"),
        categorize_experience_expr().alias("experience_category"),
        F.col("education_req"),
        F.col("salary_range"),
        parse_salary_expr("salary_range", "min").alias("salary_min"),
        parse_salary_expr("salary_range", "max").alias("salary_max"),
        F.col("job_requirements"),
        F.col("job_responsibilities"),
        extract_skills_expr().alias("skills"),
        F.col("posted_date"),
        F.to_date(F.col("posted_date"), "yyyy-MM-dd").alias("posted_date_parsed"),
        F.col("source_platform"),
    )

    # Add salary midpoint
    processed = processed.withColumn(
        "salary_mid",
        F.when(
            F.col("salary_min").isNotNull() & F.col("salary_max").isNotNull(),
            (F.col("salary_min") + F.col("salary_max")) / 2,
        ).otherwise(F.coalesce(F.col("salary_min"), F.col("salary_max"))),
    )

    # Add skills count
    processed = processed.withColumn(
        "skills_count", F.size(F.col("skills"))
    )

    print(f"Processed {processed.count()} rows.")
    processed.show(5, truncate=40)

    return processed


def compute_aggregations(spark: SparkSession, df):
    print("Computing Aggregations...")

    aggregations = {}

    # 1. Jobs by location
    agg_location = (
        df.groupBy("location")
        .agg(
            F.count("*").alias("job_count"),
            F.avg("salary_mid").alias("avg_salary"),
        )
        .orderBy(F.desc("job_count"))
    )
    print("\nJobs by Location:")
    agg_location.show(10, truncate=False)
    aggregations["by_location"] = agg_location

    # 2. Jobs by type
    agg_type = (
        df.groupBy("job_type")
        .agg(F.count("*").alias("job_count"))
        .orderBy(F.desc("job_count"))
    )
    print("\nJobs by Type:")
    agg_type.show(10, truncate=False)
    aggregations["by_type"] = agg_type

    # 3. Jobs by experience category
    agg_exp = (
        df.groupBy("experience_category")
        .agg(
            F.count("*").alias("job_count"),
            F.avg("salary_mid").alias("avg_salary"),
        )
        .orderBy(F.desc("job_count"))
    )
    print("\nJobs by Experience Level:")
    agg_exp.show(10, truncate=False)
    aggregations["by_experience"] = agg_exp

    # 4. Top skills
    agg_skills = (
        df.select(F.explode("skills").alias("skill"))
        .groupBy("skill")
        .agg(F.count("*").alias("demand_count"))
        .orderBy(F.desc("demand_count"))
    )
    print("\nTop Skills:")
    agg_skills.show(20, truncate=False)
    aggregations["by_skill"] = agg_skills

    # 5. Top hiring companies
    agg_company = (
        df.groupBy("company_name")
        .agg(F.count("*").alias("job_count"))
        .orderBy(F.desc("job_count"))
    )
    print("\nTop Hiring Companies:")
    agg_company.show(10, truncate=False)
    aggregations["by_company"] = agg_company

    # 6. Jobs over time (by month)
    agg_time = (
        df.filter(F.col("posted_date_parsed").isNotNull())
        .withColumn("posted_month", F.date_format("posted_date_parsed", "yyyy-MM"))
        .groupBy("posted_month")
        .agg(F.count("*").alias("job_count"))
        .orderBy("posted_month")
    )
    print("\nJobs Posted Over Time:")
    agg_time.show(20, truncate=False)
    aggregations["by_month"] = agg_time

    # 7. Salary distribution
    agg_salary = (
        df.filter(F.col("salary_mid").isNotNull())
        .select("job_title", "company_name", "location", "salary_min", "salary_max", "salary_mid", "experience_category")
        .orderBy(F.desc("salary_mid"))
    )
    print("\nSalary Distribution (top 10):")
    agg_salary.show(10, truncate=40)
    aggregations["salary_detail"] = agg_salary

    return aggregations


def write_to_mongodb(spark: SparkSession, processed_df, aggregations: dict):
    print("Writing Results to MongoDB...")

    # Write processed jobs
    (
        processed_df.write
        .format("mongodb")
        .option("connection.uri", MONGO_URI)
        .option("database", "abd")
        .option("collection", PROCESSED_COLLECTION)
        .mode("overwrite")
        .save()
    )
    print(f"Written processed data -> abd.{PROCESSED_COLLECTION}")

    # Write each aggregation
    for name, agg_df in aggregations.items():
        collection_name = f"{AGG_PREFIX}{name}"
        (
            agg_df.write
            .format("mongodb")
            .option("connection.uri", MONGO_URI)
            .option("database", "abd")
            .option("collection", collection_name)
            .mode("overwrite")
            .save()
        )
        print(f"Written aggregation -> abd.{collection_name}")


def main():
    print("Starting Spark Processing & Analysis...")

    spark = create_spark_session()

    try:
        # Read from MongoDB
        df = read_from_mongodb(spark)

        # Process & transform
        processed = process_data(spark, df)

        # Compute aggregations
        aggregations = compute_aggregations(spark, processed)

        # Write results back to MongoDB
        write_to_mongodb(spark, processed, aggregations)

        print("\nSpark processing complete.")

    finally:
        spark.stop()


if __name__ == "__main__":
    main()
