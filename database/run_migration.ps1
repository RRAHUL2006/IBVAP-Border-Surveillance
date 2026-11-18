# IBVAP - Run the column migration on your live PostgreSQL database
# Open PowerShell in D:\Downloads\IBVAP_fixed and run:
#   .\database\run_migration.ps1

$env:PGPASSWORD = "1Rahul2006"

& "psql" `
    --host=127.0.0.1 `
    --port=5432 `
    --username=postgres `
    --dbname=ibvap `
    --file="database\migrate_fix_columns.sql"

Write-Host ""
Write-Host "Migration complete. Check the column lists above - you should see"
Write-Host "  cameras:    camera_id, zone, status, updated_at"
Write-Host "  detections: ..., event_id"
Write-Host "  vehicles:   ..., event_id"
