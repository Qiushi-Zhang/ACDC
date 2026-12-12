"""Safe structured classification from saved CLI events, never raw credentials."""
import json
def classify(stage):
    capacity=0;events=0
    for path in (stage/'workspace/.tool-logs').glob('*.log'):
        with path.open(errors='replace') as stream:
            for line in stream:
                try:event=json.loads(line)
                except ValueError:continue
                if event.get('type')!='error':continue
                events+=1
                if 'Selected model is at capacity' in str(event.get('message','')):capacity+=1
    return {'category':'model_capacity' if capacity else 'unclassified_helper_failure',
            'capacity_events':capacity,'error_events':events,
            'note':'Observed CLI errors; not a complete explanation of latency or usage.'}
