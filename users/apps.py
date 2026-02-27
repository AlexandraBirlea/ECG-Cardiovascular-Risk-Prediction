import csv

from django.apps import AppConfig




class UsersConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'users'

    def ready(self):

        from django.apps import apps
        ECGCode = apps.get_model("users", "ECGCode")
        with open("uploads/scp_statements.csv", newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)
            try:
                for row in reader:
                    egc_code, _ = ECGCode.objects.update_or_create(
                        category=row.get("category", ""),
                        defaults={
                            "description": row.get("description", ""),
                            "statement_category": row.get("Statement Category", ""),
                            "SCP_ECG_Statement_Description": row.get("SCP-ECG Statement Description", ""),
                            "diagnostic_subclass": row.get("diagnostic_subclass", "")
                        }
                    )
            except Exception as e:
                print(f"Error processing row {row}: {e}")
