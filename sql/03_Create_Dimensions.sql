/* =====================================================================================
   03_Create_Dimensions.sql  -  conformed dimensions (dbo)
   Primary keys and CHECK constraints are declared here; UNIQUE business keys and
   secondary indexes in 06, foreign keys in 07.  Idempotent (IF OBJECT_ID ... IS NULL).
   Convention: every dimension has a 'NA' (not applicable) member, and where the source
   publishes an all-categories figure a separate 'T'/'TOTAL' member, so fact foreign keys
   are NOT NULL and natural-key uniqueness works without NULL ambiguity.
   ===================================================================================== */
USE Egypt_Economic_DB;
GO
SET NOCOUNT ON;
GO
IF OBJECT_ID(N'dbo.Dim_Date', N'U') IS NULL
CREATE TABLE dbo.Dim_Date (
    Date_Key            INT          NOT NULL CONSTRAINT PK_Dim_Date PRIMARY KEY,   -- yyyymmdd
    Full_Date           DATE         NOT NULL,
    [Year]              SMALLINT     NOT NULL,
    [Quarter]           TINYINT      NOT NULL CONSTRAINT CK_Dim_Date_Quarter CHECK ([Quarter] BETWEEN 1 AND 4),
    [Month]             TINYINT      NOT NULL CONSTRAINT CK_Dim_Date_Month CHECK ([Month] BETWEEN 1 AND 12),
    Month_Name          VARCHAR(10)  NOT NULL,
    Month_Short         CHAR(3)      NOT NULL,
    Day_Of_Month        TINYINT      NOT NULL,
    Day_Of_Week_ISO     TINYINT      NOT NULL,   -- 1 = Monday ... 7 = Sunday
    Day_Name            VARCHAR(10)  NOT NULL,
    Year_Month          CHAR(7)      NOT NULL,   -- 'YYYY-MM'
    Year_Quarter        CHAR(7)      NOT NULL,   -- 'YYYY-Qn'
    Is_Month_Start      BIT          NOT NULL,
    Is_Quarter_Start    BIT          NOT NULL,
    Is_Year_Start       BIT          NOT NULL,
    Is_Egypt_Weekend    BIT          NOT NULL,   -- Friday / Saturday
    Fiscal_Year_Start   SMALLINT     NOT NULL,   -- Egyptian FY runs 1 July - 30 June
    Fiscal_Year_Label   VARCHAR(9)   NOT NULL,   -- e.g. 'FY2023/24'
    Fiscal_Quarter      TINYINT      NOT NULL
);
GO
IF OBJECT_ID(N'dbo.Dim_Frequency', N'U') IS NULL
CREATE TABLE dbo.Dim_Frequency (
    Frequency_Code      VARCHAR(2)   NOT NULL CONSTRAINT PK_Dim_Frequency PRIMARY KEY,
    Frequency_Name      VARCHAR(40)  NOT NULL,
    Periods_Per_Year    SMALLINT     NULL,
    Description         NVARCHAR(300) NULL
);
GO
IF OBJECT_ID(N'dbo.Dim_Governorate', N'U') IS NULL
CREATE TABLE dbo.Dim_Governorate (
    Governorate_Key     INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Dim_Governorate PRIMARY KEY,
    Governorate_Code    VARCHAR(10)   NOT NULL,      -- 'EG' national, 'EG01'.. OCHA/CAPMAS P-code
    Governorate_Name_EN NVARCHAR(100) NOT NULL,
    Governorate_Name_AR NVARCHAR(100) NULL,
    Region_EN           NVARCHAR(60)  NULL,          -- CAPMAS grouping: Urban / Lower / Upper / Frontier
    Is_National         BIT           NOT NULL CONSTRAINT DF_Dim_Governorate_IsNat DEFAULT (0),
    Source_Note         NVARCHAR(300) NULL
);
GO
IF OBJECT_ID(N'dbo.Dim_Sector', N'U') IS NULL
CREATE TABLE dbo.Dim_Sector (
    Sector_Key          INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Dim_Sector PRIMARY KEY,
    Sector_Code         VARCHAR(40)   NOT NULL,
    Sector_Name_EN      NVARCHAR(200) NOT NULL,
    Classification      VARCHAR(40)   NOT NULL,      -- Total | ISIC4 section | ISIC4 aggregate | Institutional | ILO sector | NA
    ISIC4_Section       CHAR(1)       NULL,
    Parent_Sector_Code  VARCHAR(40)   NULL,
    Sort_Order          SMALLINT      NULL
);
GO
IF OBJECT_ID(N'dbo.Dim_Gender', N'U') IS NULL
CREATE TABLE dbo.Dim_Gender (
    Gender_Key          TINYINT       NOT NULL CONSTRAINT PK_Dim_Gender PRIMARY KEY,
    Gender_Code         VARCHAR(3)    NOT NULL,
    Gender_Name_EN      NVARCHAR(30)  NOT NULL,
    Gender_Name_AR      NVARCHAR(30)  NULL
);
GO
IF OBJECT_ID(N'dbo.Dim_Education', N'U') IS NULL
CREATE TABLE dbo.Dim_Education (
    Education_Key       SMALLINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Dim_Education PRIMARY KEY,
    Education_Code      VARCHAR(20)   NOT NULL,
    Education_Name_EN   NVARCHAR(120) NOT NULL,
    Classification      VARCHAR(40)   NOT NULL,      -- ILO aggregate levels (ISCED-11 based)
    Sort_Order          SMALLINT      NULL
);
GO
IF OBJECT_ID(N'dbo.Dim_Age_Group', N'U') IS NULL
CREATE TABLE dbo.Dim_Age_Group (
    Age_Group_Key       SMALLINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Dim_Age_Group PRIMARY KEY,
    Age_Group_Code      VARCHAR(20)   NOT NULL,
    Age_Group_Name_EN   NVARCHAR(60)  NOT NULL,
    Classification      VARCHAR(40)   NOT NULL,      -- ILO age classification (YTHADULT, 10YRBANDS, ...) or WB
    Age_From            TINYINT       NULL,
    Age_To              TINYINT       NULL,
    Is_Youth            BIT           NOT NULL CONSTRAINT DF_Dim_Age_IsYouth DEFAULT (0),
    Sort_Order          SMALLINT      NULL
);
GO
IF OBJECT_ID(N'dbo.Dim_Urban_Rural', N'U') IS NULL
CREATE TABLE dbo.Dim_Urban_Rural (
    Urban_Rural_Key     TINYINT       NOT NULL CONSTRAINT PK_Dim_Urban_Rural PRIMARY KEY,
    Urban_Rural_Code    VARCHAR(3)    NOT NULL,
    Urban_Rural_Name_EN NVARCHAR(30)  NOT NULL,
    Urban_Rural_Name_AR NVARCHAR(30)  NULL
);
GO
IF OBJECT_ID(N'dbo.Dim_Source', N'U') IS NULL
CREATE TABLE dbo.Dim_Source (
    Source_Key          INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Dim_Source PRIMARY KEY,
    Source_Code         VARCHAR(40)   NOT NULL,
    Organization        NVARCHAR(200) NOT NULL,
    Dataset_Name        NVARCHAR(300) NOT NULL,
    Primary_Producer    NVARCHAR(200) NULL,          -- e.g. 'CAPMAS (Labour Force Survey)' when republished by ILO
    Original_URL        NVARCHAR(1000) NULL,
    Access_Method       NVARCHAR(100) NULL,          -- API / bulk file / legacy project file
    Verification_Status VARCHAR(20)   NOT NULL
        CONSTRAINT CK_Dim_Source_Verif CHECK (Verification_Status IN ('VERIFIED','PARTIALLY_VERIFIED','NEEDS_REVIEW','UNAVAILABLE')),
    Notes               NVARCHAR(MAX) NULL
);
GO
IF OBJECT_ID(N'dbo.Dim_Currency', N'U') IS NULL
CREATE TABLE dbo.Dim_Currency (
    Currency_Key        SMALLINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Dim_Currency PRIMARY KEY,
    Currency_Code       VARCHAR(3)    NOT NULL,      -- ISO 4217; 'NA' = not applicable; 'XDR' = SDR
    Currency_Name_EN    NVARCHAR(60)  NOT NULL,
    Units_Per_Quote     SMALLINT      NOT NULL CONSTRAINT DF_Dim_Currency_Units DEFAULT (1)  -- CBE quotes JPY per 100
);
GO
IF OBJECT_ID(N'dbo.Dim_Indicator', N'U') IS NULL
CREATE TABLE dbo.Dim_Indicator (
    Indicator_Key       INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Dim_Indicator PRIMARY KEY,
    Indicator_Code      VARCHAR(80)   NOT NULL,
    Indicator_Name      NVARCHAR(400) NOT NULL,
    Target_Fact         VARCHAR(40)   NOT NULL,
    Pillar              VARCHAR(40)   NOT NULL,      -- Prices & Wages | Labor Market | Migration | Context
    Category            NVARCHAR(100) NULL,
    Unit                NVARCHAR(100) NULL,
    Source_Indicator_Code VARCHAR(120) NULL,
    Definition          NVARCHAR(MAX) NULL,
    Is_Derived          BIT           NOT NULL CONSTRAINT DF_Dim_Indicator_Derived DEFAULT (0),
    Derivation_Method   NVARCHAR(MAX) NULL
);
GO
IF OBJECT_ID(N'dbo.Dim_Commodity', N'U') IS NULL
CREATE TABLE dbo.Dim_Commodity (
    Commodity_Key       INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Dim_Commodity PRIMARY KEY,
    Commodity_Code      VARCHAR(80)   NOT NULL,
    Commodity_Name_EN   NVARCHAR(150) NOT NULL,
    Category            NVARCHAR(100) NULL,
    Standard_Unit       VARCHAR(20)   NULL,          -- kg | litre | piece
    Is_Core_Basket      BIT           NOT NULL CONSTRAINT DF_Dim_Commodity_Core DEFAULT (0)
);
GO
IF OBJECT_ID(N'dbo.Dim_Destination_Country', N'U') IS NULL
CREATE TABLE dbo.Dim_Destination_Country (
    Country_Key         INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Dim_Destination_Country PRIMARY KEY,
    ISO3                VARCHAR(3)    NOT NULL,      -- 'NA' = not applicable, 'WLD' = world total
    M49_Code            SMALLINT      NULL,
    Country_Name_EN     NVARCHAR(150) NOT NULL,
    Country_Name_AR     NVARCHAR(150) NULL,
    Region_EN           NVARCHAR(100) NULL,
    Is_GCC              BIT           NOT NULL CONSTRAINT DF_Dim_Country_GCC DEFAULT (0),
    Is_Historic_Code    BIT           NOT NULL CONSTRAINT DF_Dim_Country_Hist DEFAULT (0)
);
GO
IF OBJECT_ID(N'dbo.Dim_Expenditure_Category', N'U') IS NULL
CREATE TABLE dbo.Dim_Expenditure_Category (
    Expenditure_Key     SMALLINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Dim_Expenditure_Category PRIMARY KEY,
    Expenditure_Code    VARCHAR(20)   NOT NULL,      -- COICOP 1999 division (CP00 = all items)
    Expenditure_Name_EN NVARCHAR(150) NOT NULL,
    Classification      VARCHAR(40)   NOT NULL,
    Sort_Order          SMALLINT      NULL
);
GO
SELECT s.name AS [schema], t.name AS [table] FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id
WHERE s.name = 'dbo' AND t.name LIKE 'Dim[_]%' ORDER BY t.name;
GO
