import google.generativeai as genai
from PIL import Image
import io
import json
import os
import joblib
import bcrypt
import jwt
import base64
import numpy as np
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv

# Load environment variables
load_dotenv()
# After this line:
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')

# Add this:
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)
    print("✅ Gemini API configured successfully")
else:
    print("⚠️ Warning: GEMINI_API_KEY not found")

# Initialize Flask app
app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": "*"}})

# Configuration
SUPABASE_URL = os.getenv('SUPABASE_URL')
SUPABASE_KEY = os.getenv('SUPABASE_KEY')
JWT_SECRET = os.getenv('SECRET_KEY', 'your-secret-key-change-this')

# Initialize Supabase
try:
    from supabase import create_client, Client
    supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
    SUPABASE_CONNECTED = True
    print("✅ Supabase connected successfully")
except Exception as e:
    print(f"⚠️ Warning: Could not connect to Supabase - {e}")
    supabase = None
    SUPABASE_CONNECTED = False

# Load ML models
try:
    risk_classifier = joblib.load('models/risk_classifier.pkl')
    risk_encoder = joblib.load('models/risk_encoder.pkl')
    risk_scaler = joblib.load('models/risk_scaler.pkl')
    MODELS_LOADED = True
    print("✅ ML Models loaded successfully")
except Exception as e:
    print(f"⚠️ Warning: Could not load models - {e}")
    risk_classifier = None
    risk_encoder = None
    risk_scaler = None
    MODELS_LOADED = False

# Knowledge Base
INGREDIENT_DATA = {
    'water': {'risk': 0, 'beneficial': True, 'category': 'solvent'},
    'aqua': {'risk': 0, 'beneficial': True, 'category': 'solvent'},
    'glycerin': {'risk': 5, 'beneficial': True, 'category': 'humectant'},
    'niacinamide': {'risk': 10, 'beneficial': True, 'category': 'vitamin'},
    'hyaluronic acid': {'risk': 5, 'beneficial': True, 'category': 'humectant'},
    'sodium hyaluronate': {'risk': 5, 'beneficial': True, 'category': 'humectant'},
    'retinol': {'risk': 40, 'beneficial': True, 'category': 'anti-aging'},
    'fragrance': {'risk': 60, 'beneficial': False, 'category': 'fragrance'},
    'parfum': {'risk': 60, 'beneficial': False, 'category': 'fragrance'},
    'alcohol': {'risk': 50, 'beneficial': False, 'category': 'solvent'},
    'alcohol denat': {'risk': 50, 'beneficial': False, 'category': 'solvent'},
    'parabens': {'risk': 70, 'beneficial': False, 'category': 'preservative'},
    'methylparaben': {'risk': 70, 'beneficial': False, 'category': 'preservative'},
    'propylparaben': {'risk': 70, 'beneficial': False, 'category': 'preservative'},
    'sulfates': {'risk': 65, 'beneficial': False, 'category': 'surfactant'},
    'sls': {'risk': 65, 'beneficial': False, 'category': 'surfactant'},
    'sodium lauryl sulfate': {'risk': 65, 'beneficial': False, 'category': 'surfactant'},
    'salicylic acid': {'risk': 30, 'beneficial': True, 'category': 'exfoliant'},
    'vitamin c': {'risk': 15, 'beneficial': True, 'category': 'antioxidant'},
    'ascorbic acid': {'risk': 15, 'beneficial': True, 'category': 'antioxidant'},
    'cetearyl alcohol': {'risk': 10, 'beneficial': True, 'category': 'emollient'},
    'cetyl alcohol': {'risk': 10, 'beneficial': True, 'category': 'emollient'},
    'shea butter': {'risk': 5, 'beneficial': True, 'category': 'emollient'},
    'coconut oil': {'risk': 35, 'beneficial': True, 'category': 'oil'},
    'jojoba oil': {'risk': 10, 'beneficial': True, 'category': 'oil'},
}

HARMFUL_INGREDIENTS = {
    'high_risk': ['parabens', 'methylparaben', 'propylparaben', 'butylparaben',
                  'formaldehyde', 'toluene', 'phthalates', 'triclosan'],
    'moderate_risk': ['sulfates', 'sls', 'sodium lauryl sulfate', 'fragrance', 
                      'parfum', 'alcohol denat'],
    'comedogenic': ['coconut oil', 'cocoa butter', 'isopropyl myristate'],
    'irritants': ['menthol', 'camphor', 'eucalyptus']
}

SKIN_TYPE_CONCERNS = {
    'sensitive': ['fragrance', 'parfum', 'alcohol', 'sulfates', 'retinol', 'alcohol denat'],
    'dry': ['alcohol', 'sulfates', 'alcohol denat', 'sls'],
    'oily': ['coconut oil', 'palm oil', 'mineral oil'],
    'acne': ['coconut oil', 'palm oil', 'isopropyl myristate']
}

# Product Database (Simulated)
PRODUCT_DATABASE = {
    'cerave moisturizing cream': {
        'name': 'CeraVe Moisturizing Cream',
        'ingredients': 'water, glycerin, cetearyl alcohol, caprylic triglyceride, cetyl alcohol, ceramide np, ceramide ap, ceramide eop, carbomer, dimethicone, hyaluronic acid, cholesterol, sodium lauroyl lactylate, xanthan gum',
        'category': 'moisturizer',
        'brand': 'CeraVe',
        'concerns': ['dry skin', 'eczema', 'sensitive skin'],
        'suitable_skin_types': ['dry', 'normal', 'sensitive']
    },
    'cerave hydrating cleanser': {
        'name': 'CeraVe Hydrating Facial Cleanser',
        'ingredients': 'water, glycerin, cetearyl alcohol, phenoxyethanol, stearyl alcohol, cetyl alcohol, ceramide np, ceramide ap, ceramide eop, carbomer, hyaluronic acid, cholesterol, sodium lauroyl lactylate, xanthan gum',
        'category': 'cleanser',
        'brand': 'CeraVe',
        'concerns': ['dry skin', 'normal skin'],
        'suitable_skin_types': ['dry', 'normal', 'sensitive']
    },
    'neutrogena hydro boost': {
        'name': 'Neutrogena Hydro Boost Water Gel',
        'ingredients': 'water, dimethicone, glycerin, dimethicone crosspolymer, phenoxyethanol, dimethicone peg-10 phosphate, synthetic beeswax, trehalose, sodium hyaluronate, ethylhexylglycerin, cetearyl olivate, sorbitan olivate, dimethiconol, sodium polyacrylate',
        'category': 'moisturizer',
        'brand': 'Neutrogena',
        'concerns': ['hydration', 'dry skin'],
        'suitable_skin_types': ['all']
    },
    'la roche-posay toleriane': {
        'name': 'La Roche-Posay Toleriane Double Repair Moisturizer',
        'ingredients': 'water, glycerin, dimethicone, niacinamide, cetearyl alcohol, phenoxyethanol, ceramide np, ceramide ap, ceramide eop, sodium hyaluronate',
        'category': 'moisturizer',
        'brand': 'La Roche-Posay',
        'concerns': ['sensitive skin', 'redness'],
        'suitable_skin_types': ['sensitive', 'normal', 'dry']
    },
    'the ordinary niacinamide': {
        'name': 'The Ordinary Niacinamide 10% + Zinc 1%',
        'ingredients': 'water, niacinamide, pentylene glycol, zinc pca, dimethyl isosorbide, tamarindus indica seed gum, xanthan gum, isoceteth-20, ethoxydiglycol, phenoxyethanol, chlorphenesin',
        'category': 'serum',
        'brand': 'The Ordinary',
        'concerns': ['acne', 'pores', 'oil control'],
        'suitable_skin_types': ['oily', 'acne', 'combination']
    }
}

# Allergy Analysis Knowledge Base
ALLERGY_SYMPTOMS = {
    'redness': ['fragrance', 'alcohol', 'essential oils', 'sulfates'],
    'itching': ['fragrance', 'parabens', 'formaldehyde', 'preservatives'],
    'burning': ['alcohol', 'fragrance', 'acids', 'retinol'],
    'rash': ['fragrance', 'preservatives', 'dyes', 'sulfates'],
    'hives': ['fragrances', 'preservatives', 'proteins'],
    'swelling': ['fragrances', 'preservatives', 'proteins']
}

REMEDIES = {
    'fragrance': 'Switch to fragrance-free products. Apply aloe vera gel to soothe irritation.',
    'parabens': 'Use paraben-free products. Apply colloidal oatmeal to calm skin.',
    'sulfates': 'Choose sulfate-free cleansers. Use gentle, creamy cleansers instead.',
    'alcohol': 'Avoid alcohol-based products. Use hydrating, alcohol-free alternatives.',
    'retinol': 'Reduce retinol concentration or frequency. Always use sunscreen.',
}

# Helper Functions
def calculate_ingredient_features(ingredients_list):
    features = {
        'ingredient_count': len(ingredients_list),
        'high_risk_count': 0,
        'moderate_risk_count': 0,
        'comedogenic_count': 0,
        'irritant_count': 0,
        'beneficial_count': 0
    }
    
    for ing in ingredients_list:
        if any(harmful in ing for harmful in HARMFUL_INGREDIENTS['high_risk']):
            features['high_risk_count'] += 1
        if any(harmful in ing for harmful in HARMFUL_INGREDIENTS['moderate_risk']):
            features['moderate_risk_count'] += 1
        if any(harmful in ing for harmful in HARMFUL_INGREDIENTS['comedogenic']):
            features['comedogenic_count'] += 1
        if any(harmful in ing for harmful in HARMFUL_INGREDIENTS['irritants']):
            features['irritant_count'] += 1
        
        ing_data = INGREDIENT_DATA.get(ing, {})
        if ing_data.get('beneficial', False):
            features['beneficial_count'] += 1
    
    features['risk_score'] = (
        (features['high_risk_count'] * 3) + 
        (features['moderate_risk_count'] * 2) + 
        (features['comedogenic_count'] * 1.5) + 
        (features['irritant_count'] * 1)
    ) * 10
    features['risk_score'] = min(features['risk_score'], 100)
    
    if features['ingredient_count'] > 0:
        features['beneficial_score'] = (features['beneficial_count'] / features['ingredient_count'] * 100)
    else:
        features['beneficial_score'] = 0
    
    return features

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization')
        
        if not token:
            return jsonify({'error': 'Token is missing'}), 401
        
        try:
            if token.startswith('Bearer '):
                token = token.split(' ')[1]
            
            data = jwt.decode(token, JWT_SECRET, algorithms=['HS256'])
            current_user = data['user_id']
        except:
            return jsonify({'error': 'Invalid token'}), 401
        
        return f(current_user, *args, **kwargs)
    
    return decorated

# Routes
@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({
        'status': 'healthy',
        'message': 'Dermamon API is running! 🚀',
        'models_loaded': MODELS_LOADED,
        'database_connected': SUPABASE_CONNECTED,
        'timestamp': datetime.now().isoformat()
    })

@app.route('/api/auth/signup', methods=['POST', 'OPTIONS'])
def signup():
    if request.method == 'OPTIONS':
        return '', 204
        
    if not SUPABASE_CONNECTED:
        return jsonify({'error': 'Database not connected'}), 503
        
    try:
        data = request.get_json()
        email = data.get('email')
        password = data.get('password')
        name = data.get('name', '')
        
        if not email or not password:
            return jsonify({'error': 'Email and password required'}), 400
        
        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        
        response = supabase.table('users').insert({
            'email': email,
            'password': hashed_password.decode('utf-8'),
            'name': name,
            'created_at': datetime.now().isoformat()
        }).execute()
        
        user_id = response.data[0]['id']
        
        token = jwt.encode({
            'user_id': user_id,
            'exp': datetime.utcnow() + timedelta(days=30)
        }, JWT_SECRET, algorithm='HS256')
        
        return jsonify({
            'success': True,
            'token': token,
            'user': {
                'id': user_id,
                'email': email,
                'name': name
            }
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/auth/login', methods=['POST', 'OPTIONS'])
def login():
    if request.method == 'OPTIONS':
        return '', 204
        
    if not SUPABASE_CONNECTED:
        return jsonify({'error': 'Database not connected'}), 503
        
    try:
        data = request.get_json()
        email = data.get('email')
        password = data.get('password')
        
        if not email or not password:
            return jsonify({'error': 'Email and password required'}), 400
        
        response = supabase.table('users').select('*').eq('email', email).execute()
        
        if not response.data:
            return jsonify({'error': 'Invalid credentials'}), 401
        
        user = response.data[0]
        
        if not bcrypt.checkpw(password.encode('utf-8'), user['password'].encode('utf-8')):
            return jsonify({'error': 'Invalid credentials'}), 401
        
        token = jwt.encode({
            'user_id': user['id'],
            'exp': datetime.utcnow() + timedelta(days=30)
        }, JWT_SECRET, algorithm='HS256')
        
        return jsonify({
            'success': True,
            'token': token,
            'user': {
                'id': user['id'],
                'email': user['email'],
                'name': user['name']
            }
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/user/profile', methods=['GET', 'PUT', 'OPTIONS'])
@token_required
def user_profile(current_user):
    if request.method == 'OPTIONS':
        return '', 204
        
    if not SUPABASE_CONNECTED:
        return jsonify({'error': 'Database not connected'}), 503
        
    try:
        if request.method == 'GET':
            response = supabase.table('users').select('id, email, name, profile_picture').eq('id', current_user).execute()
            
            if not response.data:
                return jsonify({'error': 'User not found'}), 404
            
            return jsonify({
                'success': True,
                'user': response.data[0]
            })
        
        elif request.method == 'PUT':
            data = request.get_json()
            update_data = {}
            
            if 'name' in data:
                update_data['name'] = data['name']
            if 'profile_picture' in data:
                update_data['profile_picture'] = data['profile_picture']
            
            response = supabase.table('users').update(update_data).eq('id', current_user).execute()
            
            return jsonify({
                'success': True,
                'user': response.data[0]
            })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/predict', methods=['POST', 'OPTIONS'])
def predict():
    if request.method == 'OPTIONS':
        return '', 204
        
    try:
        data = request.get_json()
        product_text = data.get('product', '').strip().lower()
        skin_type = data.get('skin_type', 'normal').lower()
        allergies = data.get('allergies', '').lower()
        
        if not product_text:
            return jsonify({'error': 'Product information required'}), 400
        
        # Check if it's a product name in database
        product_info = PRODUCT_DATABASE.get(product_text, None)
        
        if product_info:
            # Use product from database
            ingredients = [i.strip().lower() for i in product_info['ingredients'].split(',')]
            product_name = product_info['name']
            product_details = {
                'name': product_info['name'],
                'brand': product_info['brand'],
                'category': product_info['category'],
                'suitable_for': product_info['suitable_skin_types'],
                'concerns_addressed': product_info['concerns']
            }
        else:
            # Treat as ingredient list
            ingredients = [i.strip().lower() for i in product_text.split(',')]
            product_name = "Custom Product"
            product_details = None
        
        # Calculate features
        features = calculate_ingredient_features(ingredients)
        
        # ML Prediction
        feature_vector = [
            features['ingredient_count'],
            features['high_risk_count'],
            features['moderate_risk_count'],
            features['comedogenic_count'],
            features['irritant_count'],
            features['beneficial_count'],
            features['beneficial_score'],
            0, 0, 0
        ]
        
        ml_prediction = None
        ml_confidence = None
        
        if MODELS_LOADED:
            try:
                feature_scaled = risk_scaler.transform([feature_vector])
                prediction_encoded = risk_classifier.predict(feature_scaled)[0]
                ml_prediction = risk_encoder.inverse_transform([prediction_encoded])[0]
                
                if hasattr(risk_classifier, 'predict_proba'):
                    probas = risk_classifier.predict_proba(feature_scaled)[0]
                    ml_confidence = float(max(probas) * 100)
                else:
                    ml_confidence = 95.0
            except Exception as e:
                print(f"ML prediction error: {e}")
        
        # Risk calculation
        risk_score = features['risk_score']
        if risk_score < 20:
            risk_category = "Low"
            safe = True
        elif risk_score < 40:
            risk_category = "Moderate"
            safe = True
        else:
            risk_category = "High"
            safe = False
        
        if ml_prediction:
            risk_category = ml_prediction
            safe = risk_category in ['Low', 'Moderate']
        
        # Analyze ingredients
        high_risk = []
        moderate_risk = []
        beneficial = []
        allergy_warnings = []
        skin_warnings = []
        
        for ingredient in ingredients:
            ing_data = INGREDIENT_DATA.get(ingredient, {'risk': 30, 'beneficial': False})
            risk = ing_data['risk']
            
            if risk >= 50:
                high_risk.append(ingredient)
            elif risk >= 25:
                moderate_risk.append(ingredient)
            
            if ing_data['beneficial']:
                beneficial.append(ingredient)
            
            if allergies and ingredient in allergies:
                allergy_warnings.append(f"⚠️ Contains {ingredient} (you're allergic)")
            
            if skin_type in SKIN_TYPE_CONCERNS:
                if ingredient in SKIN_TYPE_CONCERNS[skin_type]:
                    skin_warnings.append(f"⚠️ {ingredient} may not be suitable for {skin_type} skin")
        
        # Recommendations
        recommendations = []
        if high_risk:
            recommendations.append(f"⚠️ Consider avoiding: {', '.join(high_risk[:3])}")
        if allergy_warnings:
            recommendations.append("🚫 Choose alternatives without your allergens")
        if len(beneficial) < len(ingredients) * 0.3:
            recommendations.append("💡 Look for products with more beneficial ingredients")
        
        recommendations.append("🧪 Always patch test new products")
        
        response_data = {
            'success': True,
            'product_name': product_name,
            'prediction': {
                'safe': safe,
                'risk_score': round(risk_score, 1),
                'risk_category': risk_category,
                'confidence': ml_confidence if ml_confidence else 87.5,
                'model_used': 'ML' if MODELS_LOADED and ml_prediction else 'Rule-based'
            },
            'analysis': {
                'total_ingredients': len(ingredients),
                'high_risk_count': len(high_risk),
                'moderate_risk_count': len(moderate_risk),
                'beneficial_count': len(beneficial),
                'high_risk_ingredients': high_risk,
                'beneficial_ingredients': beneficial,
                'all_ingredients': ingredients
            },
            'allergy_warnings': allergy_warnings,
            'skin_type_warnings': skin_warnings,
            'recommendations': recommendations,
            'skin_type_compatibility': '✅ Suitable' if not skin_warnings else '⚠️ Use with caution'
        }
        
        if product_details:
            response_data['product_details'] = product_details
        
        return jsonify(response_data)
    
    except Exception as e:
        print(f"Error in predict: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/recommend', methods=['POST', 'OPTIONS'])
def recommend():
    if request.method == 'OPTIONS':
        return '', 204
        
    try:
        data = request.get_json()
        skin_type = data.get('skin_type', 'normal').lower()
        concern = data.get('concern', 'general').lower()
        
        concern_mapping = {
            'acne': 'acne',
            'aging': 'normal',
            'dryness': 'dry',
            'dark_spots': 'normal',
            'sensitivity': 'sensitive'
        }
        
        mapped_concern = concern_mapping.get(concern, skin_type)
        
        recommendations_db = {
            'dry': {
                'products': ['CeraVe Moisturizing Cream', 'La Roche-Posay Toleriane', 'Neutrogena Hydro Boost'],
                'ingredients': ['Hyaluronic Acid', 'Glycerin', 'Ceramides', 'Shea Butter']
            },
            'oily': {
                'products': ['Cetaphil Oil Control', 'La Roche-Posay Effaclar', 'Neutrogena Oil-Free'],
                'ingredients': ['Niacinamide', 'Salicylic Acid', 'Tea Tree Oil']
            },
            'sensitive': {
                'products': ['Vanicream Gentle Cleanser', 'CeraVe Hydrating Cleanser', 'Aveeno Ultra-Calming'],
                'ingredients': ['Colloidal Oatmeal', 'Centella Asiatica', 'Allantoin']
            },
            'acne': {
                'products': ['CeraVe SA Cleanser', 'Paula\'s Choice BHA', 'The Ordinary Niacinamide'],
                'ingredients': ['Salicylic Acid', 'Benzoyl Peroxide', 'Niacinamide', 'Tea Tree Oil']
            },
            'normal': {
                'products': ['CeraVe Daily Moisturizer', 'Neutrogena Gentle Cleanser', 'Simple Moisturizer'],
                'ingredients': ['Hyaluronic Acid', 'Vitamin E', 'Glycerin']
            }
        }
        
        result = recommendations_db.get(skin_type, recommendations_db.get(mapped_concern, recommendations_db['normal']))
        
        return jsonify({
            'success': True,
            'recommendations': result['products'],
            'beneficial_ingredients': result['ingredients'],
            'skin_type': skin_type,
            'concern': concern
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/allergy/analyze', methods=['POST', 'OPTIONS'])
def analyze_allergy():
    if request.method == 'OPTIONS':
        return '', 204
        
    try:
        data = request.get_json()
        symptoms = data.get('symptoms', '').lower()
        suspected = data.get('suspected_ingredients', '').lower()
        image_data = data.get('image', None)
        
        # Validate: either symptoms or image must be provided
        if not symptoms and not image_data:
            return jsonify({'error': 'Either symptoms or image required'}), 400
        
        # Analyze symptoms
        likely_culprits = []
        if symptoms:
            for symptom, ingredients in ALLERGY_SYMPTOMS.items():
                if symptom in symptoms:
                    likely_culprits.extend(ingredients)
            likely_culprits = list(set(likely_culprits))
        
        # Get remedies
        remedies_list = []
        for culprit in likely_culprits:
            if culprit in REMEDIES:
                remedies_list.append({
                    'ingredient': culprit,
                    'remedy': REMEDIES[culprit]
                })
        
        # Real AI image analysis using Gemini
        image_analysis = None
        if image_data and GEMINI_API_KEY:
            try:
                # Decode Base64 to image
                image_bytes = base64.b64decode(image_data)
                image = Image.open(io.BytesIO(image_bytes))
                
                # Initialize Gemini model
                model = genai.GenerativeModel('gemini-2.5-flash')
                
                # Create analysis prompt
                symptom_context = f"User reported symptoms: {symptoms}" if symptoms else "No symptoms described"
                suspected_context = f"Suspected ingredients: {suspected}" if suspected else ""
                
                prompt = f"""
                Analyze this skin condition image carefully.
                {symptom_context}
                {suspected_context}
                
                Provide a detailed dermatological analysis in this exact JSON format:
                {{
                    "severity": "mild/moderate/severe",
                    "type": "condition name (e.g., contact dermatitis, eczema, allergic reaction)",
                    "confidence": 85,
                    "observations": ["observation 1", "observation 2", "observation 3"],
                    "recommendations": ["recommendation 1", "recommendation 2", "recommendation 3"]
                }}
                
                Be specific about visible symptoms like redness, swelling, texture changes, distribution pattern, etc.
                Provide practical, actionable recommendations.
                ONLY return valid JSON, no other text.
                """
                
                # Get AI analysis
                response = model.generate_content([prompt, image])
                
                # Parse response
                response_text = response.text.strip()
                
                # Clean up markdown code blocks if present
                if '```json' in response_text:
                    response_text = response_text.split('```json')[1].split('```')[0].strip()
                elif '```' in response_text:
                    response_text = response_text.split('```')[1].split('```')[0].strip()
                
                # Parse JSON
                image_analysis = json.loads(response_text)
                
                print(f"✅ Gemini analysis successful: {image_analysis['type']}")
                
            except json.JSONDecodeError as e:
                print(f"JSON parsing error: {e}")
                print(f"Response was: {response_text}")
                image_analysis = {
                    'severity': 'moderate',
                    'type': 'analysis incomplete',
                    'confidence': 50,
                    'observations': ['Image received but could not be fully analyzed', 'Please consult a dermatologist'],
                    'recommendations': ['Seek professional medical advice', 'Avoid scratching affected area']
                }
            except Exception as e:
                print(f"Gemini API error: {e}")
                image_analysis = {
                    'severity': 'unknown',
                    'type': 'analysis failed',
                    'confidence': 0,
                    'observations': ['Could not analyze image - API error'],
                    'recommendations': ['Please try again', 'Consult a dermatologist for accurate diagnosis']
                }
        elif image_data and not GEMINI_API_KEY:
            image_analysis = {
                'severity': 'unknown',
                'type': 'API key missing',
                'confidence': 0,
                'observations': ['Gemini API key not configured'],
                'recommendations': ['Add GEMINI_API_KEY to .env file']
            }
        
        # If no symptoms were provided but we have image analysis, try to extract likely culprits
        if not likely_culprits and image_analysis and image_analysis.get('observations'):
            # Basic extraction from observations
            likely_culprits = ['unknown allergen - see image analysis']
        
        # Default remedies if none found
        if not remedies_list:
            remedies_list = [{
                'ingredient': 'general',
                'remedy': 'Apply cool compress and use gentle, fragrance-free products'
            }]
        
        return jsonify({
            'success': True,
            'symptoms_detected': symptoms.split(',') if symptoms else ['analyzed from image'],
            'likely_culprits': likely_culprits if likely_culprits else ['See image analysis for details'],
            'remedies': remedies_list,
            'image_analysis': image_analysis,
            'general_advice': [
                '🩺 Stop using the suspected product immediately',
                '🧊 Apply cold compress to reduce inflammation',
                '💧 Use gentle, fragrance-free products',
                '👨‍⚕️ Consult a dermatologist if symptoms persist or worsen'
            ]
        })
    
    except Exception as e:
        print(f"Error in analyze_allergy: {e}")
        return jsonify({'error': str(e)}), 500
    
    
@app.route('/api/reviews', methods=['POST', 'OPTIONS'])
@token_required
def add_review(current_user):
    if request.method == 'OPTIONS':
        return '', 204
        
    if not SUPABASE_CONNECTED:
        return jsonify({'error': 'Database not connected'}), 503
        
    try:
        data = request.get_json()
        
        response = supabase.table('reviews').insert({
            'user_id': current_user,
            'product_name': data.get('product_name'),
            'rating': data.get('rating'),
            'review_text': data.get('review_text'),
            'skin_type': data.get('skin_type'),
            'created_at': datetime.now().isoformat()
        }).execute()
        
        return jsonify({
            'success': True,
            'review': response.data[0]
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/reviews/<product_name>', methods=['GET'])
def get_reviews(product_name):
    if not SUPABASE_CONNECTED:
        return jsonify({'success': True, 'reviews': [], 'count': 0})
        
    try:
        response = supabase.table('reviews').select('*').eq('product_name', product_name).execute()
        
        return jsonify({
            'success': True,
            'reviews': response.data,
            'count': len(response.data)
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# @app.route('/api/chat', methods=['POST', 'OPTIONS'])
# def chat():
    if request.method == 'OPTIONS':
        return '', 204
        
    try:
        data = request.get_json()
        message = data.get('message', '').lower()
        user_id = data.get('user_id', 'guest')
        
        responses = {
            'hello': 'Hi there! 👋 I\'m Dermamon, your skincare assistant. How can I help you today?',
            'hi': 'Hello! 😊 What would you like to know about skincare?',
            'help': 'I can help you with:\n• Product ingredient analysis\n• Skincare recommendations\n• Allergy warnings\n• Skin type advice\n\nJust ask me anything!',
            'acne': 'For acne-prone skin, I recommend looking for products with salicylic acid, niacinamide, or benzoyl peroxide. Avoid heavy oils like coconut oil. Would you like specific product recommendations?',
            'dry': 'For dry skin, look for ingredients like hyaluronic acid, glycerin, ceramides, and shea butter. Avoid alcohol and sulfates. Want me to recommend some products?',
            'sensitive': 'For sensitive skin, choose fragrance-free products with soothing ingredients like centella asiatica, colloidal oatmeal, and allantoin. Shall I suggest some gentle products?',
            'oily': 'For oily skin, look for lightweight, oil-free products with niacinamide, salicylic acid, and mattifying ingredients. Avoid heavy oils.','oily': 'For oily skin, look for lightweight, oil-free products with niacinamide, salicylic acid, and mattifying ingredients.',
            'product': 'Sure! I can help you analyze any product. Just tell me the product name or paste the ingredient list.',
            'recommend': 'I\'d be happy to recommend products! What\'s your skin type and main concern?',
            'game': '🎮 Want to play? Click on the game feature card on the homepage!',
        }
        
        bot_response = 'I\'m here to help with your skincare questions! Ask me about products, ingredients, or skin concerns.'
        for key in responses:
            if key in message:
                bot_response = responses[key]
                break
        
        return jsonify({
            'success': True,
            'response': bot_response
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/game/score', methods=['POST', 'OPTIONS'])
def save_game_score():
    if request.method == 'OPTIONS':
        return '', 204
        
    try:
        data = request.get_json()
        user_id = data.get('user_id', 'guest')
        score = data.get('score', 0)
        game_type = data.get('game_type', 'balloon_hit')
        
        if SUPABASE_CONNECTED:
            try:
                supabase.table('game_scores').insert({
                    'user_id': user_id,
                    'score': score,
                    'game_type': game_type,
                    'created_at': datetime.now().isoformat()
                }).execute()
            except:
                pass
        
        return jsonify({
            'success': True,
            'score': score
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/game/leaderboard', methods=['GET'])
def get_leaderboard():
    try:
        if SUPABASE_CONNECTED:
            response = supabase.table('game_scores')\
                .select('*')\
                .order('score', desc=True)\
                .limit(10)\
                .execute()
            
            return jsonify({
                'success': True,
                'leaderboard': response.data
            })
        else:
            # Return mock data if database not connected
            return jsonify({
                'success': True,
                'leaderboard': [
                    {'user_id': 'Demo Player 1', 'score': 350},
                    {'user_id': 'Demo Player 2', 'score': 280},
                    {'user_id': 'Demo Player 3', 'score': 210}
                ]
            })
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    
    
@app.route('/api/chat', methods=['POST', 'OPTIONS'])
def chat():
    if request.method == 'OPTIONS':
        return '', 204
        
    try:
        data = request.get_json()
        message = data.get('message', '').lower()
        user_id = data.get('user_id', 'guest')
        
        # Step 1: Check our knowledge base first for specific matches
        local_context = ""
        matched_product = None
        
        # Check if asking about specific products
        for product_key, product_info in PRODUCT_DATABASE.items():
            if product_key in message or any(word in message for word in product_key.split()):
                matched_product = product_info
                local_context += f"\n\nProduct Match Found: {product_info['name']}\n"
                local_context += f"Brand: {product_info['brand']}\n"
                local_context += f"Category: {product_info['category']}\n"
                local_context += f"Ingredients: {product_info['ingredients']}\n"
                local_context += f"Suitable for: {', '.join(product_info['suitable_skin_types'])} skin\n"
                local_context += f"Addresses: {', '.join(product_info['concerns'])}\n"
                break
        
        # Check if asking about specific ingredients
        ingredient_matches = []
        for ingredient, ing_data in INGREDIENT_DATA.items():
            if ingredient in message:
                ingredient_matches.append({
                    'name': ingredient,
                    'risk': ing_data['risk'],
                    'beneficial': ing_data['beneficial'],
                    'category': ing_data['category']
                })
        
        if ingredient_matches:
            local_context += "\n\nIngredient Information:\n"
            for ing in ingredient_matches[:3]:  # Limit to 3 ingredients
                local_context += f"- {ing['name'].title()}: "
                local_context += f"Risk Level {ing['risk']}/100, "
                local_context += f"Beneficial: {ing['beneficial']}, "
                local_context += f"Category: {ing['category']}\n"
        
        # Check for skin type mentions
        skin_type_context = ""
        for skin_type, concerns in SKIN_TYPE_CONCERNS.items():
            if skin_type in message:
                skin_type_context += f"\n\n{skin_type.title()} Skin Should Avoid:\n"
                skin_type_context += f"{', '.join(concerns)}\n"
                break
        
        # Check for allergy/symptom mentions
        symptom_context = ""
        for symptom, culprits in ALLERGY_SYMPTOMS.items():
            if symptom in message:
                symptom_context += f"\n\n'{symptom}' is often caused by:\n"
                symptom_context += f"{', '.join(culprits)}\n"
        
        # Step 2: Use Gemini with enhanced context from our database
        if GEMINI_API_KEY:
            try:
                model = genai.GenerativeModel('gemini-1.5-flash')
                
                # Build comprehensive context with our data
                system_context = f"""You are Dermamon 🧴, a friendly and expert skincare assistant AI.

YOUR KNOWLEDGE BASE:
{'-' * 50}

PRODUCTS YOU KNOW IN DETAIL:
1. CeraVe Moisturizing Cream
   - Great for: Dry, sensitive skin
   - Key ingredients: Ceramides (NP, AP, EOP), Hyaluronic Acid, Glycerin
   - Benefits: Repairs skin barrier, intense hydration
   - Safe for: Eczema, sensitive skin

2. CeraVe Hydrating Cleanser
   - Great for: Dry, normal, sensitive skin
   - Key ingredients: Ceramides, Hyaluronic Acid
   - Benefits: Gentle cleansing without stripping

3. Neutrogena Hydro Boost Water Gel
   - Great for: All skin types
   - Key ingredients: Hyaluronic Acid, Glycerin
   - Benefits: Lightweight hydration, oil-free

4. La Roche-Posay Toleriane Double Repair
   - Great for: Sensitive, irritated skin
   - Key ingredients: Niacinamide, Ceramides, Prebiotic
   - Benefits: Repairs barrier, reduces redness

5. The Ordinary Niacinamide 10% + Zinc 1%
   - Great for: Oily, acne-prone skin
   - Key ingredients: Niacinamide, Zinc PCA
   - Benefits: Oil control, minimizes pores, reduces breakouts

INGREDIENT KNOWLEDGE:
- Niacinamide (Risk: 10/100): Brightening, oil control, pore minimizing, anti-inflammatory
- Hyaluronic Acid (Risk: 5/100): Holds 1000x its weight in water, plumping, hydration
- Retinol (Risk: 40/100): Anti-aging powerhouse, but can irritate - start slow, use sunscreen
- Ceramides (Risk: 10/100): Lipids that repair skin barrier, essential for all skin types
- Salicylic Acid (Risk: 30/100): BHA exfoliant, unclogs pores, great for acne
- Vitamin C (Risk: 15/100): Antioxidant, brightening, protects from free radicals
- Glycerin (Risk: 5/100): Humectant, draws moisture into skin

HARMFUL INGREDIENTS TO AVOID:
- Parabens (Risk: 70/100): Preservatives, hormone disruptors
- Sulfates/SLS (Risk: 65/100): Harsh surfactants, strip natural oils
- Fragrance/Parfum (Risk: 60/100): Common allergen, irritant
- Alcohol Denat (Risk: 50/100): Drying, especially bad for dry/sensitive skin

SKIN TYPE SPECIFIC ADVICE:
- Sensitive Skin: Avoid fragrance, alcohol, sulfates, retinol, essential oils
- Dry Skin: Avoid alcohol, sulfates, use ceramides, hyaluronic acid, glycerin
- Oily Skin: Avoid heavy oils (coconut, palm), use niacinamide, salicylic acid
- Acne-Prone: Avoid coconut oil, use salicylic acid, niacinamide, benzoyl peroxide

ALLERGY SYMPTOMS & CULPRITS:
- Redness → Usually from: fragrance, alcohol, essential oils, sulfates
- Itching → Usually from: fragrance, parabens, formaldehyde, preservatives
- Burning → Usually from: alcohol, fragrance, acids (if too strong), retinol
- Rash → Usually from: fragrance, preservatives, dyes, sulfates

{'-' * 50}

CONTEXT FROM USER'S QUESTION:
{local_context}
{skin_type_context}
{symptom_context}

YOUR PERSONALITY:
- Friendly, warm, encouraging
- Use emojis moderately (1-2 per response)
- Be concise (2-5 sentences unless explaining complex topics)
- Sound human, not robotic
- Show enthusiasm about good products/ingredients
- Be cautious but not alarmist about harmful ingredients
- Always encourage patch testing new products

RESPONSE GUIDELINES:
- If asked about a product you know: Give specific details from YOUR KNOWLEDGE BASE above
- If asked about ingredients: Use the risk scores and benefits from YOUR DATA
- If user mentions symptoms: Reference the allergy culprits from YOUR DATABASE
- Always encourage using the "Product Analysis" feature for detailed safety checks
- If you don't have specific info, be honest but helpful
- Keep responses conversational and natural

Now respond to the user's message below:
"""

                # Generate response with full context
                full_prompt = f"{system_context}\n\nUser: {message}\n\nDermamon:"
                
                response = model.generate_content(full_prompt)
                bot_response = response.text.strip()
                
                # Add suggestion to use features if relevant
                if any(word in message for word in ['analyze', 'check', 'safe', 'test']):
                    if 'Product Analysis' not in bot_response:
                        bot_response += "\n\n💡 Want a detailed analysis? Click 'Product Analysis' to check ingredients!"
                
                print(f"✅ Gemini chat response generated (with trained data)")
                
                return jsonify({
                    'success': True,
                    'response': bot_response,
                    'powered_by': 'Gemini AI + Dermamon Database',
                    'matched_product': matched_product['name'] if matched_product else None
                })
                
            except Exception as e:
                print(f"Gemini chat error: {e}")
                # Fall through to rule-based fallback
        
        # Step 3: Fallback to rule-based responses
        bot_response = None
        
        # Product-specific responses
        if matched_product:
            bot_response = f"Great question about **{matched_product['name']}**! 🧴\n\n"
            bot_response += f"**Brand:** {matched_product['brand']}\n"
            bot_response += f"**Category:** {matched_product['category']}\n"
            bot_response += f"**Suitable for:** {', '.join(matched_product['suitable_skin_types'])} skin\n\n"
            bot_response += f"**Key ingredients:** {', '.join(matched_product['ingredients'].split(',')[:4])}\n\n"
            
            if 'sensitive' in matched_product['suitable_skin_types']:
                bot_response += "✨ Great for sensitive skin!\n"
            if 'dry' in matched_product['suitable_skin_types']:
                bot_response += "💧 Perfect for hydration!\n"
            if 'acne' in matched_product['suitable_skin_types']:
                bot_response += "🎯 Excellent for acne-prone skin!\n"
                
            bot_response += "\nWant a detailed safety analysis? Click 'Product Analysis'!"
        
        # General conversation responses
        if not bot_response:
            responses = {
                'hello': 'Hi there! 👋 I\'m Dermamon, your skincare expert. How can I help you today?',
                'hi': 'Hello! 😊 What skincare questions do you have for me?',
                'hey': 'Hey! 🧴 Ready to talk skincare? Ask me anything!',
                'help': 'I can help with:\n• Product & ingredient analysis\n• Personalized recommendations\n• Allergy detection\n• Skin type advice\n\nWhat interests you? 💡',
                
                # Ingredient queries
                'niacinamide': 'Niacinamide is amazing! 🌟 It brightens skin, controls oil, minimizes pores, and reduces inflammation. Great for most skin types, especially oily and acne-prone. Want product recommendations with niacinamide?',
                'hyaluronic': 'Hyaluronic acid is a hydration superstar! 💧 It holds 1000x its weight in water, plumps skin, and works for ALL skin types. Found in many moisturizers and serums. Need product suggestions?',
                'retinol': 'Retinol is the gold standard for anti-aging! ✨ But start slowly (2-3x per week), always use sunscreen, and expect some initial irritation. Not ideal for sensitive skin beginners. Want gentle alternatives?',
                'vitamin c': 'Vitamin C brightens, protects, and fights aging! ☀️ Look for L-Ascorbic Acid. Use in the morning with sunscreen for best results. Can be unstable, so store properly. Need product picks?',
                
                # Skin type queries
                'acne': 'For acne-prone skin: ✨\n• Look for: Salicylic acid, niacinamide, benzoyl peroxide\n• Avoid: Heavy oils (coconut, palm)\n\nThe Ordinary Niacinamide is great! Want more recommendations?',
                'dry': 'For dry skin: 💧\n• Look for: Hyaluronic acid, ceramides, glycerin, shea butter\n• Avoid: Alcohol, sulfates\n\nCeraVe Moisturizing Cream is perfect! Want more options?',
                'oily': 'For oily skin: 🎯\n• Look for: Niacinamide, salicylic acid, lightweight gels\n• Avoid: Heavy oils, rich creams\n\nNeutrogena Hydro Boost is great! Need more picks?',
                'sensitive': 'For sensitive skin: 🛡️\n• Look for: Fragrance-free, centella, oatmeal, minimal ingredients\n• Avoid: Fragrance, alcohol, sulfates, essential oils\n\nLa Roche-Posay Toleriane is perfect! Want more?',
                
                # Brand queries
                'cerave': 'CeraVe is excellent! 🧴 Their Moisturizing Cream and Hydrating Cleanser are dermatologist favorites. Both contain ceramides and hyaluronic acid. Great for dry and sensitive skin. Which product interests you?',
                'neutrogena': 'Neutrogena has great options! 💙 The Hydro Boost line is super popular for hydration. Oil-free and works for all skin types. Want specific recommendations?',
                'ordinary': 'The Ordinary is amazing for affordable actives! 🧪 Their Niacinamide 10% + Zinc 1% is a cult favorite for oily/acne-prone skin. Want to know about other products?',
                
                # Actions
                'recommend': 'I\'d love to help! 💡 Click "Recommendations" for personalized product suggestions based on your skin type and concerns!',
                'analyze': 'I can analyze any product! 🔍 Click "Product Analysis" and enter the product name or ingredient list. I\'ll give you a detailed safety assessment!',
                'allergy': 'Concerned about allergies? 🩺 Click "Allergy Detection" to analyze symptoms and identify potential culprits. You can even upload a photo!',
                
                # Thanks
                'thank': 'You\'re so welcome! 😊 I\'m always here to help with your skincare journey!',
                'thanks': 'Happy to help! 🧴 Feel free to ask me anything else about skincare!',
            }
            
            # Find matching response
            for key in responses:
                if key in message:
                    bot_response = responses[key]
                    break
            
            # Default response
            if not bot_response:
                if '?' in message:
                    bot_response = 'I\'m here to help with skincare! 🧴 Ask me about:\n• Specific products (CeraVe, Neutrogena, etc.)\n• Ingredients (niacinamide, retinol, etc.)\n• Your skin concerns (acne, dryness, etc.)\n\nWhat would you like to know?'
                else:
                    bot_response = 'I\'m your skincare expert! 🧴 I can:\n✨ Analyze products & ingredients\n💡 Give personalized recommendations\n🩺 Help identify allergens\n🎮 Plus, there\'s a fun game!\n\nWhat interests you?'
        
        return jsonify({
            'success': True,
            'response': bot_response,
            'powered_by': 'Dermamon Knowledge Base'
        })
    
    except Exception as e:
        print(f"Error in chat: {e}")
        return jsonify({'error': str(e)}), 500
    
if __name__ == '__main__':
    print("\n" + "="*50)
    print("🚀 Starting Dermamon API...")
    print("="*50)
    print(f"📊 Models: {'✅' if MODELS_LOADED else '⚠️ No'}")
    print(f"🔗 Database: {'✅' if SUPABASE_CONNECTED else '⚠️ No'}")
    print(f"🌍 Server: http://localhost:5000")
    print("="*50 + "\n")
    
    app.run(debug=True, host='0.0.0.0', port=5000)