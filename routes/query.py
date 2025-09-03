from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from datetime import datetime
import os
import json

query_bp = Blueprint('query', __name__)

@query_bp.route('/ask', methods=['GET', 'POST'])
@login_required
def ask_query():
    """Ask a new query page"""
    if request.method == 'POST':
        # Get models from app context - NO MORE FACTORY CALLS
        db = current_app.extensions['sqlalchemy']
        FarmerQuery = current_app.FarmerQuery
        QueryResponse = current_app.QueryResponse
        
        # Get form data
        query_text = request.form.get('query_text', '').strip()
        query_type = request.form.get('query_type', 'text')
        crop_type = request.form.get('crop_type', '').strip() or None
        urgency = request.form.get('urgency', 'medium')
        language = request.form.get('language', current_user.preferred_language)
        
        # Validation
        if not query_text:
            flash('Please enter your query', 'error')
            return render_template('query/ask.html')
        
        # Handle file uploads
        image_path = None
        audio_path = None
        
        if 'image_file' in request.files:
            image_file = request.files['image_file']
            if image_file.filename != '' and current_app.allowed_file(image_file.filename):
                filename = secure_filename(image_file.filename)
                # Add timestamp to avoid filename conflicts
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_')
                filename = timestamp + filename
                image_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
                image_file.save(image_path)
                # Store relative path in database
                image_path = filename
        
        if 'audio_file' in request.files:
            audio_file = request.files['audio_file']
            if audio_file.filename != '' and current_app.allowed_file(audio_file.filename):
                filename = secure_filename(audio_file.filename)
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_')
                filename = timestamp + filename
                audio_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
                audio_file.save(audio_path)
                audio_path = filename
        
        try:
            # Create new query
            new_query = FarmerQuery(
                farmer_id=current_user.id,
                query_text=query_text,
                query_type=query_type,
                language=language
            )
            new_query.crop_type = crop_type
            new_query.urgency = urgency
            new_query.image_path = image_path
            new_query.audio_path = audio_path
            new_query.location = f"{current_user.village}, {current_user.district}" if current_user.village and current_user.district else None
            
            db.session.add(new_query)
            db.session.flush()  # Get the query ID
            
            # ===============================================
            # ML INTEGRATION POINT - ADD YOUR AI SERVICE HERE
            # ===============================================
            # TODO: Replace this placeholder with actual AI service call
            # 
            # Example integration:
            # ai_response = your_ai_service.process_query(
            #     query_text=query_text,
            #     language=language,
            #     crop_type=crop_type,
            #     farmer_location=new_query.location,
            #     image_path=image_path,
            #     audio_path=audio_path,
            #     farmer_context={
            #         'farm_size': current_user.farm_size,
            #         'farming_experience': current_user.farming_experience,
            #         'primary_crops': current_user.primary_crops,
            #         'district': current_user.district
            #     }
            # )
            
            # For now, create a placeholder response
            ai_response = QueryResponse(
                query_id=new_query.id,
                response_text="Thank you for your query. Our AI system is processing it and will provide an answer shortly. This is a placeholder response - your ML team member should replace this with actual AI service integration.",
                response_type='ai',
                language=language
            )
            ai_response.model_used = 'placeholder-v1.0'
            ai_response.confidence_score = 0.5
            ai_response.processing_time = 0.1
            
            # ===============================================
            # END ML INTEGRATION POINT
            # ===============================================
            
            db.session.add(ai_response)
            
            # Update query status
            new_query.status = 'answered'
            
            db.session.commit()
            
            flash('Your query has been submitted successfully!', 'success')
            return redirect(url_for('dashboard.view_query', query_id=new_query.id))
            
        except Exception as e:
            db.session.rollback()
            flash('Error submitting query. Please try again.', 'error')
            print(f"Query submission error: {e}")
    
    return render_template('query/ask.html')

@query_bp.route('/api/submit-query', methods=['POST'])
@login_required
def api_submit_query():
    """API endpoint to submit queries (for AJAX)"""
    db = current_app.extensions['sqlalchemy']
    FarmerQuery = current_app.FarmerQuery
    QueryResponse = current_app.QueryResponse
    
    try:
        data = request.get_json()
        
        # Create new query
        new_query = FarmerQuery(
            farmer_id=current_user.id,
            query_text=data.get('query_text'),
            query_type=data.get('query_type', 'text'),
            language=data.get('language', current_user.preferred_language)
        )
        new_query.crop_type = data.get('crop_type')
        new_query.urgency = data.get('urgency', 'medium')
        
        db.session.add(new_query)
        db.session.flush()
        
        # ===============================================
        # ML INTEGRATION POINT - AJAX API VERSION
        # ===============================================
        # TODO: Call your AI service here for AJAX requests
        # ai_response = your_ai_service.process_query_async(...)
        
        response = {
            'status': 'success',
            'query_id': new_query.id,
            'message': 'Query submitted successfully - AI processing...'
        }
        # ===============================================
        
        db.session.commit()
        return jsonify(response)
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'status': 'error',
            'message': 'Error submitting query'
        }), 500

@query_bp.route('/feedback/<int:response_id>', methods=['POST'])
@login_required
def submit_feedback(response_id):
    """Submit feedback for a response"""
    db = current_app.extensions['sqlalchemy']
    QueryResponse = current_app.QueryResponse
    FarmerQuery = current_app.FarmerQuery
    
    # Get the response and verify ownership
    response = db.session.query(QueryResponse).join(FarmerQuery).filter(
        QueryResponse.id == response_id,
        FarmerQuery.farmer_id == current_user.id
    ).first_or_404()
    
    # Get feedback data
    is_helpful = request.form.get('is_helpful') == 'yes'
    rating = int(request.form.get('rating', 0))
    feedback_text = request.form.get('feedback_text', '').strip() or None
    
    # Update response with feedback
    response.is_helpful = is_helpful
    response.rating = rating if 1 <= rating <= 5 else None
    response.feedback_text = feedback_text
    
    try:
        db.session.commit()
        flash('Thank you for your feedback!', 'success')
        
        # ===============================================
        # ML INTEGRATION POINT - FEEDBACK LEARNING
        # ===============================================
        # TODO: Send feedback to your ML system for learning
        # your_ml_service.record_feedback(
        #     response_id=response_id,
        #     is_helpful=is_helpful,
        #     rating=rating,
        #     feedback_text=feedback_text
        # )
        # ===============================================
        
    except Exception as e:
        db.session.rollback()
        flash('Error submitting feedback. Please try again.', 'error')
        print(f"Feedback error: {e}")
    
    return redirect(url_for('dashboard.view_query', query_id=response.query_id))

@query_bp.route('/process-image', methods=['POST'])
@login_required 
def process_image():
    """Process uploaded image for crop disease detection"""
    # ===============================================
    # ML INTEGRATION POINT - IMAGE PROCESSING
    # ===============================================
    # TODO: Implement crop disease detection
    # This endpoint can be used for real-time image analysis
    # 
    # Example:
    # if 'image' in request.files:
    #     image = request.files['image']
    #     results = your_ml_service.analyze_crop_image(image)
    #     return jsonify({
    #         'disease_detected': results.disease_name,
    #         'confidence': results.confidence,
    #         'treatment_suggestions': results.treatments
    #     })
    # ===============================================
    
    return jsonify({
        'status': 'success',
        'message': 'Image processing not implemented yet - ML integration needed'
    })

@query_bp.route('/voice-to-text', methods=['POST'])
@login_required
def voice_to_text():
    """Convert voice input to text (Malayalam support)"""
    # ===============================================
    # ML INTEGRATION POINT - VOICE PROCESSING  
    # ===============================================
    # TODO: Implement Malayalam speech-to-text
    # 
    # Example:
    # if 'audio' in request.files:
    #     audio = request.files['audio']
    #     language = request.form.get('language', 'ml')
    #     text = your_ml_service.speech_to_text(audio, language)
    #     return jsonify({
    #         'text': text,
    #         'language': language,
    #         'confidence': text.confidence
    #     })
    # ===============================================
    
    return jsonify({
        'status': 'success',
        'text': 'Voice processing not implemented yet - ML integration needed',
        'message': 'Speech-to-text service needs ML implementation'
    })