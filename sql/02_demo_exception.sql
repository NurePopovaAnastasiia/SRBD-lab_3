USE Shop_Lab1_11;
GO

CREATE OR ALTER PROCEDURE dbo.usp_demo_user_exception
AS
BEGIN
    SET NOCOUNT ON;
    THROW 51001, 'Demo user exception raised by SQL Server.', 1;
END;
GO
