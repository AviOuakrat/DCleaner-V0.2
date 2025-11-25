from time import time


def timer(nom_etape):
    def log_timer(funct ):
        def wrapper(*args, **kwargs):
            t1 = time()
            result = funct(*args, **kwargs)
            execution_time = round(time()-t1, 2)
            print(f"Temps d'exécution de {nom_etape}: {execution_time} secondes \n ")
            return result
        return wrapper
    return log_timer