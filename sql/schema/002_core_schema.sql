USE Egypt_Economic_DB;
GO

IF OBJECT_ID('dbo.Dim_Source', 'U') IS NULL
CREATE TABLE dbo.Dim_Source (
    Source_ID INT IDENTITY(1,1) PRIMARY KEY,
    Organization NVARCHAR(250) NOT NULL,
    Dataset_Name NVARCHAR(250) NOT NULL,
    Source_URL NVARCHAR(1000) NULL,
    Publication_Date DATE NULL,
    Retrieved_At DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    Notes NVARCHAR(MAX) NULL
);
GO

IF OBJECT_ID('dbo.Dim_Governorate', 'U') IS NULL
CREATE TABLE dbo.Dim_Governorate (
    Governorate_ID INT IDENTITY(1,1) PRIMARY KEY,
    Governorate_Name_EN NVARCHAR(150) NOT NULL UNIQUE,
    Governorate_Name_AR NVARCHAR(150) NULL
);
GO

IF OBJECT_ID('dbo.Dim_Date', 'U') IS NULL
CREATE TABLE dbo.Dim_Date (
    Date_ID INT IDENTITY(1,1) PRIMARY KEY,
    Full_Date DATE NOT NULL UNIQUE,
    [Year] SMALLINT NOT NULL,
    [Month] TINYINT NULL,
    [Quarter] TINYINT NULL,
    Frequency NVARCHAR(20) NOT NULL
);
GO

-- Flexible observation table preserves each indicator's original frequency and dimensions.
-- Add specialized fact tables/views after confirming source schemas and data definitions.
IF OBJECT_ID('dbo.Fact_Economic_Observation', 'U') IS NULL
CREATE TABLE dbo.Fact_Economic_Observation (
    Observation_ID BIGINT IDENTITY(1,1) PRIMARY KEY,
    Dataset_Name NVARCHAR(100) NOT NULL,
    Indicator_Name NVARCHAR(200) NOT NULL,
    Period_Start DATE NOT NULL,
    Period_End DATE NULL,
    Frequency NVARCHAR(20) NOT NULL,
    Governorate_ID INT NULL,
    Urban_Rural NVARCHAR(30) NULL,
    Gender NVARCHAR(30) NULL,
    Age_Group NVARCHAR(50) NULL,
    Education_Level NVARCHAR(100) NULL,
    Economic_Sector NVARCHAR(150) NULL,
    Category NVARCHAR(200) NULL,
    Value DECIMAL(20,6) NULL,
    Unit NVARCHAR(100) NULL,
    Currency_Code CHAR(3) NULL,
    Source_ID INT NOT NULL,
    Original_Value NVARCHAR(200) NULL,
    Loaded_At DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_Fact_Observation_Governorate
        FOREIGN KEY (Governorate_ID) REFERENCES dbo.Dim_Governorate(Governorate_ID),
    CONSTRAINT FK_Fact_Observation_Source
        FOREIGN KEY (Source_ID) REFERENCES dbo.Dim_Source(Source_ID)
);
GO

CREATE INDEX IX_Fact_Observation_Dataset_Period
ON dbo.Fact_Economic_Observation(Dataset_Name, Period_Start);
GO
